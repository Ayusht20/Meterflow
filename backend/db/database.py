from psycopg2.pool import SimpleConnectionPool
import os
from fastapi import HTTPException
import dotenv

dotenv.load_dotenv()

db_pool = SimpleConnectionPool(
    minconn=1,
    maxconn=12,   
    dsn=os.getenv("DATABASE_URL")
)

def get_db():
    try:
        conn = db_pool.getconn()
        yield conn
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        print("DB ERROR:", e)
        raise HTTPException(status_code=500, detail="DB connection failed")
    finally:
        if conn:
            db_pool.putconn(conn)