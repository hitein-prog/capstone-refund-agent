import pandas as pd
from sklearn.ensemble import RandomForestClassifier


class RefundRiskPredictor:
    def __init__(self):
        self.model = RandomForestClassifier(n_estimators=50, random_state=42)
        self._train_baseline_model()

    def _train_baseline_model(self):
        # Synthetic historical training data:
        # [order_amount, past_returns_60d, account_age_days, chargeback_history, is_restricted_category]
        training_data = pd.DataFrame(
            [
                [80.0, 0, 500, 0, 0, 0],    # Low risk
                [150.0, 1, 365, 0, 0, 0],   # Low risk
                [45.0, 0, 200, 0, 0, 0],    # Low risk
                [300.0, 1, 400, 0, 0, 0],   # Low risk
                [650.0, 4, 25, 1, 1, 1],    # High risk
                [550.0, 3, 40, 0, 1, 1],    # High risk
                [220.0, 5, 60, 1, 0, 1],    # High risk
                [720.0, 2, 15, 0, 1, 1],    # High risk
                [190.0, 4, 90, 1, 1, 1],    # High risk
                [110.0, 0, 700, 0, 0, 0],   # Low risk
            ],
            columns=[
                "order_amount",
                "past_returns_60d",
                "account_age_days",
                "chargeback_history",
                "is_restricted_category",
                "high_risk_label",
            ],
        )

        X = training_data.drop(columns=["high_risk_label"])
        y = training_data["high_risk_label"]
        self.model.fit(X, y)

    def predict(
        self,
        order_amount: float,
        past_returns_60d: int,
        account_age_days: int,
        chargeback_history: int,
        item_category: str,
    ) -> dict:
        restricted = 1 if item_category.lower() in ["clearance", "opened electronics", "perishable"] else 0
        features = pd.DataFrame(
            [[order_amount, past_returns_60d, account_age_days, chargeback_history, restricted]],
            columns=[
                "order_amount",
                "past_returns_60d",
                "account_age_days",
                "chargeback_history",
                "is_restricted_category",
            ],
        )

        risk_prob = float(self.model.predict_proba(features)[0][1])
        if risk_prob >= 0.65:
            risk_tier = "HIGH"
        elif risk_prob >= 0.35:
            risk_tier = "MEDIUM"
        else:
            risk_tier = "LOW"

        return {
            "risk_tier": risk_tier,
            "risk_probability": round(risk_prob, 2),
            "restricted_category": bool(restricted),
        }
