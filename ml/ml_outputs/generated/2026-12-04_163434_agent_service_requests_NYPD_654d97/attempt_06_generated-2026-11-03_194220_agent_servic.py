import numpy as np
from sklearn.linear_model import ElasticNet

def forecast(series, horizon, seasonal_period):
    values = list(series)
    ratios = []
    for index in range(seasonal_period, len(values)):
        ratios.append(values[index] / max(values[index - seasonal_period], 1.0))
    rows = []
    targets = []
    for index in range(1, len(ratios)):
        rows.append([ratios[index - 1]])
        targets.append(ratios[index])
    model = ElasticNet(alpha=0.01, l1_ratio=0.5)
    model.fit(np.asarray(rows), np.asarray(targets))
    history = list(values)
    ratio = ratios[len(ratios) - 1]
    predictions = []
    for step in range(horizon):
        ratio = float(model.predict(np.asarray([ratio]).reshape(1, -1))[0])
        ratio = min(max(ratio, 0.5), 2.0)
        value = history[len(history) - seasonal_period] * ratio
        predictions.append(float(value))
        history.append(value)
    return predictions