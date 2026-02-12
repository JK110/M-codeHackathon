from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime


from database import user_collection, logs_collection
from models import UserSchema, LogSchema
from logic import get_health_nudge

# --- App Initialization ---
app = FastAPI()

# --- CORS Configuration ---
# This allows the React Frontend (running on a different port) to communicate with this Backend.
origins = [
    "http://localhost:5173", # Vite Localhost (Standard React port)
    "http://localhost:3000", # Alternative React port
    "*"                      # Allow all origins (Useful for Hackathon demos, restrict in production)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Root Endpoint (Health Check) ---
# Use this to verify if the server is running correctly.
@app.get("/")
async def root():
    return {"message": "Sugar Tracker API is running 🚀"}

# --- 1. User Onboarding (Signup-Free) ---
# This endpoint handles the initial user setup without requiring email/password.
# It uses a device-generated UUID to track the user.
@app.post("/onboard")
async def onboard_user(user: UserSchema):
    # Check if the user already exists in the database
    existing_user = await user_collection.find_one({"user_id": user.user_id})
    
    # If user exists, do nothing and return success
    if existing_user:
        return {"message": "User already exists", "status": "ok"}
    
    # If new user, convert Pydantic model to dictionary and insert into MongoDB
    user_dict = user.dict()
    await user_collection.insert_one(user_dict)
    
    return {"message": "User onboarded successfully!", "status": "success"}

# --- 2. Get User Stats ---
# This endpoint fetches the user's current Streak and XP to display on the Dashboard.
@app.get("/user/{user_id}")
async def get_user_stats(user_id: str):
    # Find user by their Device ID
    user = await user_collection.find_one({"user_id": user_id})
    
    if user:
        return {
            "streak": user.get("streak_count", 0),
            "xp": user.get("total_xp", 0),
            "age": user.get("age"),
            "weight": user.get("weight")
        }
    
    # If user is not found (first time opening app), return 0 stats
    return {"streak": 0, "xp": 0}

# --- 3. Log Sugar (Core Feature) ---
# This endpoint handles logging a sugar item (e.g., "Cold Drink").
# It performs 3 actions: Saves Log, Updates Gamification, Generates Insight.
@app.post("/log-sugar")
async def log_sugar(log: LogSchema):
    # Step A: Save the log entry to the 'sugar_logs' collection
    log_dict = log.dict()
    await logs_collection.insert_one(log_dict)

    # Step B: Gamification Logic (Update XP and Streak)
    user = await user_collection.find_one({"user_id": log.user_id})
    
    new_xp = 0
    new_streak = 0
    
    if user:
        current_xp = user.get("total_xp", 0)
        current_streak = user.get("streak_count", 0)
        
        # Logic: Award +10 XP for every log
        new_xp = current_xp + 10
        
        # Logic: Simple Streak Increment (For Hackathon demo purposes)
        # In a real production app, you would check dates to ensure daily streaks.
        new_streak = current_streak + 1 
        
        # Update the user's document in MongoDB
        await user_collection.update_one(
            {"user_id": log.user_id},
            {"$set": {"total_xp": new_xp, "streak_count": new_streak}}
        )
    else:
        # Fallback if a user logs without onboarding (should rarely happen)
        new_xp = 10
        new_streak = 1

    # Step C: Context-Aware Insight (The "Smart Brain")
    # Get the current hour to determine if it's late night, morning, etc.
    current_hour = datetime.now().hour
    
    # Call the logic function to get a personalized nudge based on item, steps, and time
    nudge = get_health_nudge(log.item_name, log.steps, current_hour)

    # Return the response to the Frontend
    return {
        "status": "logged",
        "reward": {
            "xp_gained": 10,
            "total_xp": new_xp,
            "current_streak": new_streak
        },
        "nudge": nudge # This object contains the 'insight' and 'action' for the popup
    }