# MCP Weather Server - Educational Example
# This is a complete Model Context Protocol (MCP) server that provides weather data
# MCP allows AI assistants like Claude to call external tools and access data

# === IMPORTS ===
# These are the essential libraries we need for our MCP server
from typing import Any  # For type hints - helps with code clarity and IDE support
import httpx  # Modern async HTTP client for making API requests
from mcp.server.fastmcp import FastMCP  # The main MCP server framework

# === SERVER INITIALIZATION ===
# Create our MCP server instance with a unique name
# This name will identify our server when connecting to MCP clients like Claude Desktop
mcp = FastMCP("weather")

# === CONFIGURATION CONSTANTS ===
# These are settings that won't change during server execution
NWS_API_BASE = "https://api.weather.gov"  # National Weather Service API endpoint
USER_AGENT = "weather-app/1.0"  # Identifies our app to the NWS API (required by their terms)

# === HELPER FUNCTIONS ===
# These functions do the "heavy lifting" but aren't exposed as MCP tools

async def make_nws_request(url: str) -> dict[str, Any] | None:
    """
    Make a request to the NWS API with proper error handling.
    
    This is an async function because network requests can take time,
    and we don't want to block the entire server while waiting.
    
    Returns None if the request fails, otherwise returns the JSON data.
    """
    # Set up headers that the NWS API requires
    headers = {
        "User-Agent": USER_AGENT,  # NWS requires this to identify our application
        "Accept": "application/geo+json"  # Tell the API we want GeoJSON format
    }
    
    # Use async context manager to ensure the HTTP client is properly closed
    async with httpx.AsyncClient() as client:
        try:
            # Make the actual HTTP request with a 30-second timeout
            response = await client.get(url, headers=headers, timeout=30.0)
            response.raise_for_status()  # Raises an exception if HTTP status indicates error
            return response.json()  # Parse and return the JSON response
        except Exception:
            # If anything goes wrong (network error, timeout, bad JSON, etc.)
            # we return None instead of crashing the server
            return None

def format_alert(feature: dict) -> str:
    """
    Format a single weather alert from the NWS API into a readable string.
    
    The NWS API returns alerts in GeoJSON format with properties nested
    inside each "feature". This function extracts the important info.
    """
    props = feature["properties"]  # Extract the properties object
    return f"""
Event: {props.get('event', 'Unknown')}
Area: {props.get('areaDesc', 'Unknown')}
Severity: {props.get('severity', 'Unknown')}
Description: {props.get('description', 'No description available')}
Instructions: {props.get('instruction', 'No specific instructions provided')}
"""

# === MCP TOOLS ===
# These are the functions that will be exposed to MCP clients like Claude
# The @mcp.tool() decorator tells FastMCP to register these as callable tools

@mcp.tool()
async def get_alerts(state: str) -> str:
    """
    Get weather alerts for a US state.
    
    This is an MCP TOOL - it will appear in Claude's tool list and can be called
    by the AI assistant when users ask about weather alerts.
    
    Args:
        state: Two-letter US state code (e.g. CA, NY, WA)
        
    Returns:
        A formatted string containing all active alerts for the state
    """
    # Build the URL for the NWS alerts API endpoint
    # This gets all active alerts for a specific state
    url = f"{NWS_API_BASE}/alerts/active/area/{state}"
    
    # Make the API request using our helper function
    data = await make_nws_request(url)

    # Handle the case where the API request failed
    if not data or "features" not in data:
        return "Unable to fetch alerts or no alerts found."

    # Handle the case where there are no active alerts
    if not data["features"]:
        return "No active alerts for this state."

    # Process each alert and format it for display
    alerts = [format_alert(feature) for feature in data["features"]]
    return "\n---\n".join(alerts)  # Join multiple alerts with separator

@mcp.tool()
async def get_forecast(latitude: float, longitude: float) -> str:
    """
    Get weather forecast for a location using coordinates.
    
    This is another MCP TOOL that Claude can call when users ask for weather forecasts.
    The NWS API requires a two-step process: first get the grid point, then get the forecast.
    
    Args:
        latitude: Latitude of the location (e.g., 47.6101 for Bellevue, WA)
        longitude: Longitude of the location (e.g., -122.2015 for Bellevue, WA)
        
    Returns:
        A formatted string containing the weather forecast
    """
    # STEP 1: Get the forecast grid endpoint for this location
    # The NWS API first needs to determine which weather office serves this location
    points_url = f"{NWS_API_BASE}/points/{latitude},{longitude}"
    points_data = await make_nws_request(points_url)

    if not points_data:
        return "Unable to fetch forecast data for this location."

    # STEP 2: Extract the forecast URL from the points response
    # The points API tells us which specific URL to use for the forecast
    forecast_url = points_data["properties"]["forecast"]
    forecast_data = await make_nws_request(forecast_url)

    if not forecast_data:
        return "Unable to fetch detailed forecast."

    # STEP 3: Format the forecast data for display
    # The API returns multiple "periods" (today, tonight, tomorrow, etc.)
    periods = forecast_data["properties"]["periods"]
    forecasts = []
    
    # Only show the next 5 periods to keep the response manageable
    for period in periods[:5]:
        forecast = f"""
{period['name']}:
Temperature: {period['temperature']}°{period['temperatureUnit']}
Wind: {period['windSpeed']} {period['windDirection']}
Forecast: {period['detailedForecast']}
"""
        forecasts.append(forecast)

    return "\n---\n".join(forecasts)  # Join all periods with separators

# === SERVER STARTUP ===
# This is the entry point that starts our MCP server
if __name__ == "__main__":
    # Start the FastMCP server using stdio transport
    # This means the server communicates via standard input/output
    # which is how MCP clients like Claude Desktop connect to servers
    mcp.run(transport='stdio')
