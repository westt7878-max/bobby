"""Linux release interlocks, offline backups and supervisor. Synthetic only."""
import os
import fcntl
import sqlite3
import signal
import subprocess
import sys
import time
from pathlib import Path
from contextlib import closing

class Guard:
    """Exclusive process ownership and durable dirty marker. Never auto-clear a crash."""
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.fd=os.open(str(self.path)+".lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.marker=Path(str(self.path)+".dirty")
            self.unclean=self.marker.exists()
            fd=os.open(self.marker,os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW,0o600)
            try:os.fsync(fd)
            finally:os.close(fd)
            self.sync()
        except BaseException:
            os.close(self.fd);raise
    def sync(self):
        fd=os.open(self.path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    def close(self,clean=False):
        try:
            if clean:
                self.marker.unlink(missing_ok=True);self.sync()
        finally:os.close(self.fd)

def backup(source,target):
    """Offline-only, no overwrite. Caller holds source guard."""
    source,target=Path(source),Path(target)
    if not source.is_file():raise ValueError("missing source")
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as a, closing(sqlite3.connect(target)) as b:
            if a.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:raise ValueError("source corrupt")
            a.backup(b)
            if b.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:raise ValueError("backup corrupt")
        with target.open("rb") as f:os.fsync(f.fileno())
        fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    except BaseException:
        target.unlink(missing_ok=True);raise

def supervise(command,heartbeat,timeout=15):
    """External process watchdog; terminates on stale heartbeat, never auto-restarts."""
    heartbeat=Path(heartbeat)
    heartbeat.unlink(missing_ok=True)
    child=subprocess.Popen(command)
    started=time.monotonic()
    try:
        while child.poll() is None:
            time.sleep(.25)
            age=time.time()-heartbeat.stat().st_mtime if heartbeat.exists() else time.monotonic()-started
            if age>timeout:
                child.kill();child.wait();return 70
        return child.returncode
    finally:
        if child.poll() is None:
            child.kill();child.wait()

def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["backup","restore","supervise"])
    p.add_argument("source")
    p.add_argument("target")
    p.add_argument("command",nargs=argparse.REMAINDER)
    a=p.parse_args()
    if a.action=="supervise":
        raise SystemExit(supervise(a.command,a.source))
    source=Path(a.source).resolve();target=Path(a.target).resolve()
    # Restore into a NEW path; never overwrite an operating database.
    guard=Guard(source)
    try:backup(source,target)
    finally:guard.close(clean=not guard.unclean)

if __name__=="__main__":main()
