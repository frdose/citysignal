import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import MinMaxScaler
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from xgboost import XGBRegressor

def forecast(series, horizon, seasonal_period):
    # Scale the series
    scaler = MinMaxScaler()
    scaled_series = scaler.fit_transform(np.array(series).reshape(-1, 1))

    # Split into training and test sets
    train_size = len(series) - horizon
    train = scaled_series[:train_size]
    test = scaled_series[train_size:]

    # Initialize and train the model
    model = GradientBoostingRegressor(n_estimators=100, learning_rate=0.1, max_depth=3, random_state=42)
    model.fit(train[:-horizon], series[:train_size - horizon])

    # Predict
    predictions = model.predict(test)
    predictions = scaler.inverse_transform(predictions.reshape(-1, 1))

    return predictions.tolist()