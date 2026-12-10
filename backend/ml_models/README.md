Put the trained Krishi Vision model here:

- `disease_model.pt` (TorchScript, from `ml/train_disease_model.py`)
- `labels.json` (class names and metrics, from the same script)

These files are not committed to git (see .gitignore). Without them the app
still stores leaf photos and checks photo quality, and says the model is not installed.
