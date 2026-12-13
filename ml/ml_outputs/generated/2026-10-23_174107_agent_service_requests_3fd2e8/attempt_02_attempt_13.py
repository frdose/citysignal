import numpy as np
from statsmodels.tsa.arima.model import ARIMA
from sklearn.metrics import mean_absolute_error, mean_squared_error, mean_absolute_percentage_error


def forecast(series, horizon, seasonal_period):
    
    # Split the series into training and validation
    train = series[:-horizon]
    valid = series[-horizon:] 
    
    # Fit ARIMA model
    model = ARIMA(train, order=(5, 1, 0))
    results = model.fit()
    
    # Forecast
    forecast = results.forecast(steps=horizon)
    
    # Calculate metrics
    mae = mean_absolute_error(valid, forecast)
    rmse = np.sqrt(mean_squared_error(valid, forecast))
    mape = mean_absolute_percentage_error(valid, forecast) * 100
    
    # Return forecast and metrics
    return forecast, mae, rmse, mape

# Example usage:
# series = np.array([...])
# forecast, mae, rmse, mape = forecast(series, 3, 12)