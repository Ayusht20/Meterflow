from fastapi import APIRouter
from backend.utils.auth import create_token,hash_password,verify_password
from backend.db.database import get_db,db_pool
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


        if stored_password.startswith("$2"):
            try:
                if not verify_password(password, stored_password):
                    raise HTTPException(status_code=401, detail="Wrong password")
            except Exception as e:
                print("BCRYPT ERROR:", e)
                raise HTTPException(status_code=500, detail="Password verification failed")

        else:
            if password != stored_password:
                raise HTTPException(status_code=401, detail="Wrong password")


            new_hashed = hash_password(password)

            cursor.execute(
                "UPDATE users SET password=%s WHERE email=%s",
                (new_hashed, email)
            )
            conn.commit()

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

    cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
    if cursor.fetchone():
        raise HTTPException(status_code=400, detail="User already exists")
    hashed = hash_password(password)
    cursor.execute(
        "INSERT INTO users (email, password) VALUES (%s, %s)",
        (email, hashed)
    )
    conn.commit()

    cursor.close()
    db_pool.putconn(conn)

    return {"message": "Signup successful"}