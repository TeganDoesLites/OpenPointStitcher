"""Learned helpers, all optional and all offline.

  backend     where a trained model comes from: a quantized TensorFlow Lite file when a TFLite runtime is installed
              and the file is present, otherwise the JSON network the repo ships, otherwise nothing, and every
              caller then uses its classical geometric path. Nothing here ever downloads anything.
  clutter     permanent structure (walls, floor, ceiling) versus clutter (furniture, people, things that move).
  self_train  pseudo-labels for scans nobody has labelled, so the point classifier can learn from the user's own
              scans on the user's own machine (tools/self_train_point_labels.py), keeping a new model only when it
              does at least as well on the hand-drawn labels.
"""
