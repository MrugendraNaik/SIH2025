
from pydantic import BaseModel
from typing import Optional, Literal, List, Any

class BBox(BaseModel):
    minx: float
    miny: float
    maxx: float
    maxy: float
