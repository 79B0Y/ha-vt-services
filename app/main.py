"""Main FastAPI application for HA Virtual Devices."""

import asyncio
import logging
import signal
import httpx
from contextlib import asynccontextmanager
from typing import Dict, List, Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ValidationError

from .models import get_config, EntityConfig, AppConfig
from .mqtt import initialize_mqtt, shutdown_mqtt, get_mqtt_manager
from .registry import get_entity_registry
from .camera import get_camera_manager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Pydantic models for API requests
class EntityCreateRequest(BaseModel):
    id: str
    name: str
    domain: str
    device_class: Optional[str] = None
    camera_source: Optional[str] = None
    enabled: bool = True
    simulator: Optional[Dict[str, Any]] = None
    auto_change: Optional[Dict[str, Any]] = None
    attributes: Dict[str, Any] = {}


class ConfigUpdateRequest(BaseModel):
    mqtt: Optional[Dict[str, Any]] = None
    camera: Optional[Dict[str, Any]] = None
    web: Optional[Dict[str, Any]] = None
    simulation_enabled: Optional[bool] = None


class SimulationToggleRequest(BaseModel):
    enabled: bool


class BatchEntityCreateRequest(BaseModel):
    domain: str
    count: int
    base_id: str
    base_name: str
    value_type: str = "random"
    device_class: Optional[str] = None
    simulator: Optional[Dict[str, Any]] = None
    auto_change: Optional[Dict[str, Any]] = None


# Application lifespan management
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""
    logger.info("Starting HA Virtual Devices service...")

    # Load configuration
    config = get_config()

    # Set log level
    logging.getLogger().setLevel(getattr(logging, config.log_level))

    # Initialize MQTT connection
    mqtt_connected = await initialize_mqtt()
    if not mqtt_connected:
        logger.error("Failed to connect to MQTT broker")

    # Initialize entity registry
    registry = get_entity_registry()
    await registry.initialize()

    # Test camera permissions
    camera_manager = get_camera_manager()
    permissions_ok = await camera_manager.test_permissions()
    if not permissions_ok:
        logger.warning("Camera permissions not available. Screenshot functionality may not work.")

    logger.info("HA Virtual Devices service started successfully")

    yield

    # Shutdown
    logger.info("Shutting down HA Virtual Devices service...")
    await registry.shutdown()
    await shutdown_mqtt()
    logger.info("Shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="HA Virtual Devices",
    description="Home Assistant Virtual Device Simulator",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="app/web/static"), name="static")

# Templates
templates = Jinja2Templates(directory="app/web/templates")


# Web Routes
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Main web interface."""
    config = get_config()
    registry = get_entity_registry()
    mqtt = get_mqtt_manager()

    entity_states = registry.get_entity_states()

    return templates.TemplateResponse("index.html", {
        "request": request,
        "config": config,
        "entity_count": len(entity_states),
        "active_entities": len([e for e in entity_states.values() if e.get("enabled", True)]),
        "mqtt_connected": mqtt.is_connected(),
        "mqtt_host": config.mqtt.host,
        "simulation_enabled": registry.simulation_enabled,
    })


# API Routes
@app.get("/api/status")
async def get_status():
    """Get system status."""
    config = get_config()
    registry = get_entity_registry()
    mqtt = get_mqtt_manager()

    entity_states = registry.get_entity_states()

    return {
        "status": "running",
        "total_entities": len(entity_states),
        "active_entities": len([e for e in entity_states.values() if e.get("enabled", True)]),
        "mqtt_connected": mqtt.is_connected(),
        "simulation_enabled": registry.simulation_enabled,
        "config": {
            "mqtt_host": config.mqtt.host,
            "mqtt_port": config.mqtt.port,
            "discovery_prefix": config.mqtt.discovery_prefix,
        }
    }


@app.get("/api/entities")
async def get_entities():
    """Get all entities."""
    registry = get_entity_registry()
    entity_states = registry.get_entity_states()

    return {
        "entities": list(entity_states.values())
    }


@app.post("/api/entities")
async def create_entity(entity_data: EntityCreateRequest):
    """Create a new entity."""
    try:
        # 验证必填字段
        if not entity_data.id or not entity_data.id.strip():
            raise HTTPException(status_code=400, detail="Entity ID is required and cannot be empty")
        if not entity_data.name or not entity_data.name.strip():
            raise HTTPException(status_code=400, detail="Entity Name is required and cannot be empty")
        
        # Create entity config
        entity_config = EntityConfig(
            id=entity_data.id.strip(),
            name=entity_data.name.strip(),
            domain=entity_data.domain,
            device_class=entity_data.device_class,
            camera_source=entity_data.camera_source,
            enabled=entity_data.enabled,
            simulator=entity_data.simulator,
            auto_change=entity_data.auto_change,
            attributes=entity_data.attributes
        )

        # Add to registry
        registry = get_entity_registry()
        success = await registry.add_entity(entity_config)

        if not success:
            raise HTTPException(status_code=400, detail="Failed to create entity")

        # Save configuration
        await registry.save_to_config()

        return {"message": "Entity created successfully", "entity_id": entity_data.id}

    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating entity: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/entities/{entity_id}")
async def delete_entity(entity_id: str):
    """Delete an entity."""
    try:
        registry = get_entity_registry()
        success = await registry.remove_entity(entity_id)

        if not success:
            raise HTTPException(status_code=404, detail="Entity not found")

        # Save configuration
        await registry.save_to_config()

        return {"message": "Entity deleted successfully"}

    except Exception as e:
        logger.error(f"Error deleting entity {entity_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/entities/batch")
async def create_entities_batch(batch_data: BatchEntityCreateRequest):
    """Create multiple entities in batch."""
    try:
        registry = get_entity_registry()
        created_entities = []
        failed_entities = []

        # Extract base number from base_id if it ends with digits
        import re
        base_id_match = re.match(r'(.+?)(\d+)$', batch_data.base_id)
        if base_id_match:
            id_prefix = base_id_match.group(1)
            start_num = int(base_id_match.group(2))
        else:
            id_prefix = batch_data.base_id + "_"
            start_num = 1

        for i in range(batch_data.count):
            try:
                # Generate incremental ID and name
                current_num = start_num + i
                if base_id_match:
                    entity_id = f"{id_prefix}{current_num:0{len(base_id_match.group(2))}d}"
                else:
                    entity_id = f"{id_prefix}{current_num}"

                entity_name = f"{batch_data.base_name} {current_num}"

                # Create entity config
                entity_config = EntityConfig(
                    id=entity_id,
                    name=entity_name,
                    domain=batch_data.domain,
                    device_class=batch_data.device_class,
                    enabled=True,
                    simulator=batch_data.simulator,
                    auto_change=batch_data.auto_change,
                    attributes={}
                )

                # Add to registry
                success = await registry.add_entity(entity_config)
                if success:
                    created_entities.append(entity_id)
                else:
                    failed_entities.append(entity_id)

            except Exception as e:
                logger.error(f"Error creating entity {entity_id}: {e}")
                failed_entities.append(f"{entity_id} (error: {str(e)})")

        # Save configuration
        await registry.save_to_config()

        result = {
            "message": f"Batch creation completed. Created: {len(created_entities)}, Failed: {len(failed_entities)}",
            "created_entities": created_entities,
            "failed_entities": failed_entities,
            "total_requested": batch_data.count,
            "total_created": len(created_entities)
        }

        return result

    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error in batch entity creation: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/entities/{entity_id}/refresh")
async def refresh_entity(entity_id: str):
    """Manually refresh an entity's state."""
    try:
        registry = get_entity_registry()

        if entity_id not in registry.entities:
            raise HTTPException(status_code=404, detail="Entity not found")

        handler = registry.entities[entity_id]
        success = await handler.publish_state()

        if not success:
            raise HTTPException(status_code=500, detail="Failed to refresh entity state")

        return {"message": "Entity refreshed successfully"}

    except Exception as e:
        logger.error(f"Error refreshing entity {entity_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/entities/ha-states")
async def get_ha_states():
    """Get entity states from Home Assistant API."""
    try:
        config = get_config()
        
        if not config.homeassistant.enabled or not config.homeassistant.token:
            raise HTTPException(status_code=400, detail="Home Assistant API not configured")
        
        headers = {
            "Authorization": f"Bearer {config.homeassistant.token}",
            "Content-Type": "application/json"
        }
        
        # Get all states from HA using async httpx
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{config.homeassistant.url}/api/states",
                headers=headers
            )
        
        if response.status_code != 200:
            raise HTTPException(status_code=response.status_code, 
                              detail=f"HA API error: {response.text}")
        
        ha_states = response.json()
        
        # Filter to only our virtual entities
        registry = get_entity_registry()
        entity_ids = list(registry.entities.keys())
        
        result = {}
        for state in ha_states:
            entity_id = state.get('entity_id', '')
            # Extract the ID part after the domain
            if '.' in entity_id:
                _, id_part = entity_id.split('.', 1)
                if id_part in entity_ids:
                    result[id_part] = {
                        "entity_id": entity_id,
                        "state": state.get('state'),
                        "attributes": state.get('attributes', {}),
                        "last_changed": state.get('last_changed'),
                        "last_updated": state.get('last_updated')
                    }
        
        return {"states": result, "total": len(result)}
        
    except httpx.RequestError as e:
        logger.error(f"Error connecting to Home Assistant: {e}")
        raise HTTPException(status_code=503, detail=f"Cannot connect to Home Assistant: {str(e)}")
    except Exception as e:
        logger.error(f"Error getting HA states: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/config")
async def get_config_api():
    """Get current configuration."""
    config = get_config()
    return config.model_dump()


@app.post("/api/config")
async def update_config(config_data: ConfigUpdateRequest):
    """Update configuration."""
    try:
        config = get_config()

        # Update configuration sections
        if config_data.mqtt:
            for key, value in config_data.mqtt.items():
                if hasattr(config.mqtt, key):
                    setattr(config.mqtt, key, value)

        if config_data.camera:
            for key, value in config_data.camera.items():
                if hasattr(config.camera, key):
                    setattr(config.camera, key, value)

        if config_data.web:
            for key, value in config_data.web.items():
                if hasattr(config.web, key):
                    setattr(config.web, key, value)

        if config_data.simulation_enabled is not None:
            config.simulation_enabled = config_data.simulation_enabled

        # Save configuration
        config_path = config.get_config_path()
        config.save_to_file(config_path)

        return {"message": "Configuration updated successfully"}

    except Exception as e:
        logger.error(f"Error updating configuration: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class HAConfigRequest(BaseModel):
    url: str
    token: Optional[str] = None
    enabled: bool = True


@app.post("/api/config/homeassistant")
async def update_ha_config(ha_config: HAConfigRequest):
    """Update Home Assistant API configuration."""
    try:
        config = get_config()
        
        config.homeassistant.url = ha_config.url
        config.homeassistant.token = ha_config.token
        config.homeassistant.enabled = ha_config.enabled
        
        # Save configuration
        config_path = config.get_config_path()
        config.save_to_file(config_path)
        
        return {"message": "Home Assistant configuration updated successfully"}
        
    except Exception as e:
        logger.error(f"Error updating HA configuration: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/actions/toggle-simulation")
async def toggle_simulation(request: SimulationToggleRequest):
    """Toggle simulation on/off."""
    try:
        registry = get_entity_registry()
        await registry.set_simulation_enabled(request.enabled)

        return {"message": f"Simulation {'enabled' if request.enabled else 'disabled'}"}

    except Exception as e:
        logger.error(f"Error toggling simulation: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/actions/republish-discovery")
async def republish_discovery():
    """Republish all discovery configurations."""
    try:
        registry = get_entity_registry()
        count = await registry.republish_all_discovery()

        return {"message": f"Republished discovery for {count} entities", "count": count}

    except Exception as e:
        logger.error(f"Error republishing discovery: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/actions/publish-states")
async def publish_states():
    """Publish all entity states."""
    try:
        registry = get_entity_registry()
        count = await registry.publish_all_states()

        return {"message": f"Published states for {count} entities", "count": count}

    except Exception as e:
        logger.error(f"Error publishing states: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/healthz")
async def health_check():
    """Health check endpoint."""
    mqtt = get_mqtt_manager()
    registry = get_entity_registry()

    entity_count = len(registry.entities)
    mqtt_connected = mqtt.is_connected()

    status = "healthy" if mqtt_connected else "degraded"

    return {
        "status": status,
        "mqtt_connected": mqtt_connected,
        "entity_count": entity_count,
        "simulation_enabled": registry.simulation_enabled,
    }


@app.get("/api/camera/test-permissions")
async def test_camera_permissions():
    """Test camera permissions."""
    try:
        camera_manager = get_camera_manager()
        permissions_ok = await camera_manager.test_permissions()

        return {
            "permissions_ok": permissions_ok,
            "message": "Screen recording permissions are available" if permissions_ok else "Screen recording permissions not available"
        }

    except Exception as e:
        logger.error(f"Error testing camera permissions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/camera/displays")
async def get_available_displays():
    """Get available display IDs."""
    try:
        camera_manager = get_camera_manager()
        displays = camera_manager.get_available_displays()

        return {
            "displays": displays,
            "message": f"Found {len(displays)} available displays"
        }

    except Exception as e:
        logger.error(f"Error getting displays: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Error handlers
@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    """Handle 404 errors."""
    return JSONResponse(
        status_code=404,
        content={"detail": "Not found"}
    )


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc: Exception):
    """Handle internal server errors."""
    logger.error(f"Internal server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )


# Graceful shutdown handling
def signal_handler(signum, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {signum}, shutting down...")
    # The lifespan context manager will handle cleanup


# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


if __name__ == "__main__":
    import uvicorn

    config = get_config()
    uvicorn.run(
        "app.main:app",
        host=config.web.host,
        port=config.web.port,
        log_level=config.log_level.lower(),
        reload=False
    )