import os
import razorpay
import dotenv

dotenv.load_dotenv()

RAZORPAY_KEY_ID = os.getenv("api_key")
RAZORPAY_KEY_SECRET = os.getenv("secret_key")


client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))