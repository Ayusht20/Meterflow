from utils.auth import create_token,hash_password,verify_password
from db.database import get_db,db_pool
from fastapi import APIRouter, Form, HTTPException

user_routes=APIRouter()


@user_routes.post("/login")
def login(email: str = Form(...), password: str = Form(...)):
    conn = get_db()
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="User not found")

        stored_password = user[2]


        if not stored_password:
            raise HTTPException(status_code=500, detail="Corrupted user data")
        try:
            if not verify_password(password, stored_password):
                raise HTTPException(status_code=401, detail="Wrong password")
        except Exception as e:
            print("BCRYPT ERROR:", e)
            raise HTTPException(status_code=500, detail="Password verification failed")
        
        token = create_token({"sub": email})
        return {"access_token": token}

    except HTTPException as e:
        raise e

    except Exception as e:
        print("LOGIN ERROR:", e)
        raise HTTPException(status_code=500, detail="Internal server error")

    finally:
        cursor.close()
        db_pool.putconn(conn)


@user_routes.post("/signup")
def signup(email: str = Form(...), password: str = Form(...)):
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        is_existing=cursor.fetchone()
        if is_existing:
            raise HTTPException(status_code=400, detail="User already exists")
        hashed = hash_password(password)
        cursor.execute(
            "INSERT INTO users (email, password) VALUES (%s, %s)",
            (email, hashed)
        )
        conn.commit()

        return {"message": "Signup successful"}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)