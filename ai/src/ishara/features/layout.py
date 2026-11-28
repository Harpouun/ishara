"""Which MediaPipe Holistic landmarks we keep, and where they sit in a raw frame of shape (K, 3)."""

POSE_POINTS = tuple(range(25))  # upper body; legs (25..32) are guessed by MediaPipe when off-screen
# fmt: off
FACE_POINTS = (
    70, 63, 105, 66, 107, 336, 296, 334, 293, 300,  # eyebrows: questions, negation
    33, 133, 159, 145, 362, 263, 386, 374,  # eyes
    61, 291, 0, 17, 13, 14, 78, 308,  # lips: mouthing
    1,  # nose tip
)
# fmt: on
HAND_POINTS = 21

POSE_START = 0
FACE_START = POSE_START + len(POSE_POINTS)
LEFT_HAND_START = FACE_START + len(FACE_POINTS)
RIGHT_HAND_START = LEFT_HAND_START + HAND_POINTS
K = RIGHT_HAND_START + HAND_POINTS

POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER = 11, 12
POSE_LEFT_WRIST, POSE_RIGHT_WRIST = 15, 16
HAND_WRIST, HAND_MIDDLE_MCP = 0, 9
