"""Every tunable constant of the recogniser, in one place. Values come from the lab evaluation of 2026-11-28."""

# Model input
WINDOW_FRAMES = 64  # frames fed to the encoder; longer signs are resampled down, shorter ones masked
EMBEDDING_DIM = 256
ENCODER_WIDTH = 192
ENCODER_CONV_BLOCKS = 3
ENCODER_CONV_KERNEL = 5
ENCODER_TRANSFORMER_LAYERS = 2
ENCODER_HEADS = 4
ENCODER_DROPOUT = 0.1
FEATURE_CLIP = 10.0  # normalised coordinates beyond this are tracking errors
REFERENCE_ASPECT = 16 / 9  # landmark y is rescaled as if every frame had this width / height (most source video)

# Pause segmenter (the deaf person lowers their hands briefly after each sign)
# Durations in seconds, measured on frame timestamps, so they hold at any camera frame rate.
REST_S = 0.25  # hands down this long after the last raised frame ends a sign
MESSAGE_END_S = 1.5  # hands down this long ends the message
MIN_SIGN_S = 0.2  # shorter raised pieces are reported as removed (no_sign)
MAX_SIGN_S = 5.0  # a sign held longer is cut
MAX_SEGMENT_FRAMES = 1024  # contract: bounded buffer per message
REST_LINE_SHOULDER_WIDTHS = 1.4  # wrist this far below the shoulders (x units of a REFERENCE_ASPECT frame) = down

# Scoring
SCORE_TEMPERATURE = 0.1  # softmax temperature over cosine scores -> confidence
TOP_K_ALTERNATIVES = 3
THRESHOLD_TARGET_PRECISION = 0.75  # export calibrates the confidence threshold to this precision

# Rejection: a raised-hands piece that matches no vocabulary sign becomes a no_sign removed span, not a guess.
# The softmax confidence only compares the vocabulary's signs with each other, so it cannot say "none of them".
SCORE_FLOOR_KEEP = 0.8  # export sets the cosine floor that keeps this share of correct calibration answers
MIN_HAND_FRAME_SHARE = 0.1  # fewer frames with a detected hand carry no handshape (3 of 1029 MSL clips are below)

# Training
TRAIN_EPOCHS = 60
TRAIN_BATCH = 128
TRAIN_LR = 1e-3
TRAIN_WEIGHT_DECAY = 0.05
TRAIN_LABEL_SMOOTHING = 0.1
TRAIN_GRAD_CLIP = 1.0
COSFACE_SCALE = 30.0
COSFACE_MARGIN = 0.25
AUG_ROTATE_DEG = 15.0
AUG_SCALE = (0.85, 1.15)
AUG_SHEAR = 0.1
AUG_SHIFT = 0.05
AUG_SPEED = (0.7, 1.4)
AUG_MIN_FRAMES = 8  # speed augmentation never shrinks a clip below this
AUG_JITTER = 0.003
AUG_MIRROR_P = 0.5
AUG_HAND_DROP_P = 0.3
SEED = 0
