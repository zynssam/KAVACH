from pydantic import BaseModel, Field
from typing import Optional, List

class GeoSearchRequest(BaseModel):
    place: str = Field(..., description="Place name or station name to search")
    crime_type: Optional[str] = Field(None, description="Optional crime type filter")
    year: Optional[int] = Field(None, description="Optional year filter")

class GeoRadiusRequest(BaseModel):
    lat: float = Field(..., description="Latitude of the center point")
    lng: float = Field(..., description="Longitude of the center point")
    radius_km: float = Field(..., description="Radius in kilometers")
    crime_type: Optional[str] = Field(None, description="Optional crime type filter")
    year: Optional[int] = Field(None, description="Optional year filter")

class FIRMapPoint(BaseModel):
    case_id: str
    crime_type: str
    police_station: str
    date: Optional[str] = None
    status: Optional[str] = None
    latitude: float
    longitude: float
    summary: str
    geocode_source: Optional[str] = None

class HotspotCluster(BaseModel):
    center_lat: float
    center_lng: float
    count: int
    top_crime_type: str

class GeoSearchResponse(BaseModel):
    points: List[FIRMapPoint]
    total: int
    message: str

class HotspotResponse(BaseModel):
    clusters: List[HotspotCluster]
    total_points: int
