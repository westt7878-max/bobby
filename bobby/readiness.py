"""Read-only readiness status; no ability to activate live trading."""
def readiness():
    return {"release":"1.0.0b1","mode":"SYNTHETIC ENGINEERING BETA",
            "technical_gate":"partial","operational_gate":"blocked","financial_gate":"unvalidated",
            "genuine_market_data":"not connected","persistent_host":"not verified",
            "model_activation":"disabled","real_order_routing":"absent",
            "required_live_paper_sessions":5,"verified_live_paper_sessions":0,
            "required_forward_sessions":30,"verified_forward_sessions":0,
            "warning":"No financial performance claim. Synthetic sessions are engineering tests only."}
