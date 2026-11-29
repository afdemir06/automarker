from __future__ import annotations




APP_TITLE = "Pastal · Variant C v0.16"


CARD_WIDTH, CARD_HEADER, CARD_ROW = 124, 88, 18


SAMPLE_SIZE_ONLY_NOTE = (
    "The RUL file was read, but reliable mapping of rule numbers to every contour vertex "
    "has not been verified. This version places only the sample-size geometry from the DXF "
    "file."
)


ROTATIONS = {
    "None": (0,),
    "180": (0, 180),
    "90": (0, 90, -90, 180),
    "45": (0, 45, -45, 90, -90, 135, -135, 180),
}


INDEPENDENT_COPY_LIMIT = 2000


EDITABLE_FIELDS = {"S": "normal", "X": "mirror_x", "Y": "mirror_y", "Rotation step": "rotation"}


PALETTE = {"S": "#d7e8f6", "X": "#f7dfc6", "Y": "#dcebd7"}
