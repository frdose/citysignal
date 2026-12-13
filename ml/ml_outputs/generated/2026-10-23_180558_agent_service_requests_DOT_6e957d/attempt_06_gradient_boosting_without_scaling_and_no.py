import numpy as np
from sklearn.ensemble import GradientBoostingRegressor


def forecast(series, horizon, seasonal_period):
    # Split into training and test sets
    train_size = len(series) - horizon
    train = series[:train_size]
    test = series[train_size:]

    # Initialize and train the model
    model = GradientBoostingRegressor(n_estimators=100, learning_rate=0.1, max_depth=3, random_state=42)
    model.fit(train[:-horizon], series[:train_size - horizon])

    # Predict
    predictions = model.predict(test)

    return predictions.tolist()