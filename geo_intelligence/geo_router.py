import os
import sys
import logging
from fastapi import APIRouter, HTTPException, Query, status
from typing import Optional, List

# Setup paths so we can import ksp_ai and local geo_intelligence modules correctly
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
ksp_ai_dir = os.path.join(project_root, "ksp_ai")
if project_root not in sys.path:
    sys.path.append(project_root)
if ksp_ai_dir not in sys.path:
    sys.path.append(ksp_ai_dir)
if current_dir not in sys.path:
    sys.path.append(current_dir)

from geo_models import (
    GeoSearchResponse, 
    HotspotResponse, 
    FIRMapPoint, 
    HotspotCluster
)
import geo_query

logger = logging.getLogger("ksp-backend.geo")

geo_router = APIRouter(prefix="/api/geo", tags=["Geospatial Intelligence"])

@geo_router.get(
    "/search",
    response_model=GeoSearchResponse,
    summary="Search FIR map points by place name/station name",
    response_description="Filtered FIR geographical map points"
)
def search_geo(
    place: str = Query(..., description="Place, landmark or area name"),
    crime_type: Optional[str] = Query(None, description="Filter by crime type"),
    year: Optional[int] = Query(None, description="Filter by year")
):
    try:
        points_data = geo_query.search_by_place(place, crime_type, year)
        points = [FIRMapPoint(**p) for p in points_data]
        return GeoSearchResponse(
            points=points,
            total=len(points),
            message=f"Found {len(points)} matching locations."
        )
    except Exception as e:
        logger.error(f"Error in search_geo: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing geospatial search: {str(e)}"
        )

@geo_router.get(
    "/radius",
    response_model=GeoSearchResponse,
    summary="Find FIR map points within a radius of a GPS point",
    response_description="Map points within radius"
)
def radius_geo(
    lat: float = Query(..., description="Latitude"),
    lng: float = Query(..., description="Longitude"),
    radius_km: float = Query(..., description="Radius in kilometers"),
    crime_type: Optional[str] = Query(None, description="Filter by crime type"),
    year: Optional[int] = Query(None, description="Filter by year")
):
    try:
        points_data = geo_query.search_by_radius(lat, lng, radius_km, crime_type, year)
        points = [FIRMapPoint(**p) for p in points_data]
        return GeoSearchResponse(
            points=points,
            total=len(points),
            message=f"Found {len(points)} locations within {radius_km} km radius."
        )
    except Exception as e:
        logger.error(f"Error in radius_geo: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing radial search: {str(e)}"
        )

@geo_router.get(
    "/hotspots",
    response_model=HotspotResponse,
    summary="Get spatial hotspot grid clusters for density mapping",
    response_description="Hotspot grid clusters sorted by count descending"
)
def hotspots_geo(
    crime_type: Optional[str] = Query(None, description="Filter by crime type"),
    year: Optional[int] = Query(None, description="Filter by year"),
    grid_size: float = Query(0.005, description="Size of grid cell in degrees (approx 500m)")
):
    try:
        clusters_data = geo_query.get_hotspot_clusters(crime_type, year, grid_size)
        clusters = [HotspotCluster(**c) for c in clusters_data]
        total_points = sum(c.count for c in clusters)
        return HotspotResponse(
            clusters=clusters,
            total_points=total_points
        )
    except Exception as e:
        logger.error(f"Error in hotspots_geo: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving hotspot clusters: {str(e)}"
        )

@geo_router.get(
    "/by-station/{station_name}",
    response_model=GeoSearchResponse,
    summary="Get FIR map points by police station name",
    response_description="Map points in police station jurisdiction"
)
def station_geo(
    station_name: str,
    crime_type: Optional[str] = Query(None, description="Filter by crime type"),
    year: Optional[int] = Query(None, description="Filter by year")
):
    try:
        points_data = geo_query.search_by_station(station_name, crime_type, year)
        points = [FIRMapPoint(**p) for p in points_data]
        return GeoSearchResponse(
            points=points,
            total=len(points),
            message=f"Found {len(points)} locations in {station_name} police station jurisdiction."
        )
    except Exception as e:
        logger.error(f"Error in station_geo: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing search by station: {str(e)}"
        )
