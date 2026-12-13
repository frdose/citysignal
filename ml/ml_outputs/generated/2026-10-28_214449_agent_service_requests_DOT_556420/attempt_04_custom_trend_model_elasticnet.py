import numpy as np
from sklearn.linear_model import ElasticNet

def forecast(series, horizon, seasonal_period):
    values = list(series)
    features = []
    targets = []
    for i in range(1, len(values)):
        features.append([i])
        targets.append(values[i])
    model = ElasticNet(alpha=1.0)
    model.fit(np.asarray(features), np.asarray(targets))
    predictions = []
    for step in range(horizon):
        next_step = len(values) + step
        prediction = float(model.predict([[next_step]])[0])
        predictions.append(float(prediction))
    return predictions