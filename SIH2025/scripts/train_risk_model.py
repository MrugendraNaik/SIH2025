# scripts/train_risk_model.py
import os, pickle
from sklearn.linear_model import LogisticRegression

# Features: [is_restricted, is_safe, is_military, is_aerodrome, is_park]
X = [
    [1,0,1,0,0],  # restricted/military
    [1,0,0,1,0],  # aerodrome
    [0,1,0,0,1],  # park (safe)
    [0,1,0,0,0],  # safe
    [0,0,0,0,0],  # neutral
]
y = [1,1,0,0,0]  # 1=UNSAFE, 0=SAFE

clf = LogisticRegression()
clf.fit(X, y)

os.makedirs("models", exist_ok=True)
with open("models/risk_model.pkl", "wb") as f:
    pickle.dump(clf, f)

print("saved models/risk_model.pkl")
