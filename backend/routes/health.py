from backend.db.database import get_db,db_pool
from fastapi import APIRouter, Form, HTTPException
from datetime import datetime


route_health=APIRouter()
@route_health.get("/")
def root():
    return {"message": "API is running 🚀"}


@route_health.get("/health")
def health_check():
    try:
        # 1. Grab a connection from the pool to test the pipeline
        conn = db_pool.getconn()
        cursor = conn.cursor()
        
        # 2. Run a lightweight query that consumes zero data footprint
        cursor.execute("SELECT 1;")
        cursor.fetchone()
        
        # 3. Clean up immediately and return connection to pool
        cursor.close()
        db_pool.putconn(conn)
        
        return {
            "status": "healthy",
            "database": "connected",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        print("HEALTH CHECK FAILED:", str(e))
        raise HTTPException(
            status_code=500, 
            detail={"status": "unhealthy", "database": "disconnected", "error": str(e)}
        )