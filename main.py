import librosa
import numpy as np
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
import cv2
from deepface import DeepFace
from collections import Counter
import threading
import bcrypt
import webbrowser
from textblob import TextBlob
from pymongo import MongoClient
from datetime import timedelta, datetime
import os
import speech_recognition as sr

from werkzeug.security import generate_password_hash

app = Flask(__name__)
app.secret_key = os.urandom(24)  # Secure session key
app.permanent_session_lifetime = timedelta(days=1)



print("Current Working Directory:", os.getcwd())
print("Templates Folder Exists:", os.path.exists("templates"))
print("Templates Files:", os.listdir("templates"))


# Connect to MongoDB
try:
    client = MongoClient("mongodb://localhost:27017/")
    db = client["emotion_db"]
    users_collection = db["users"]
    forgot_password_collection=db["forgot_password"]
    text_emotions_collection = db["text_emotions"]
    speech_emotions_collection = db["speech_emotions"]

    print("Connected to MongoDB successfully")
except Exception as e:
    print("Error connecting to MongoDB:", e)

stop_event = threading.Event()
latest_facial_emotion = {"emotion": "Detecting...", "confidence": 0}

# Expanded Emotion Keywords Dictionary
emotion_keywords = {
    "happy": ["Happy", "Joy", "Cheerful", "Excited", "Gleeful", "Bliss", "Thrilled", "Overjoyed", "Content",
              "Satisfied", "Ecstatic", "Pleasant", "Sunny", "Radiant", "Smiling", "Grateful", "Optimistic", "Delighted",
              "Bubbly", "Elated", "dance", "celebrate"],
    "sad": ["Sad", "Sorrow", "Gloomy", "Depressed", "Miserable", "Unhappy", "Melancholy", "Grief", "Downcast",
            "Tearful", "Hopeless", "Lonely", "Despair", "Wistful", "Forlorn", "Blue", "Cry", "Sorrow", "Hurt",
            "Frustrated"],
    "angry": ["Angry", "Irritated", "Annoyed", "Furious", "Rage", "Outraged", "Hostile", "Irate", "Wrathful",
              "Infuriated", "Fuming", "Heated", "Flabbergasted", "Resentful", "Impressed", "Cross", "Agitated",
              "Jolted"],
    "surprise": ["Surprise", "Astonished", "Amazing", "Startled", "Stunned", "Flabbergasted", "Astounded",
                 "Dumbfounded", "Surprised", "Baffled", "Wow", "Perplexed", "unexpected"],
    "neutral": ["Neutral", "Steady", "Calm", "Balanced", "Stable", "Composed", "Indifferent", "Unmoved", "Peaceful",
                "Even", "Detached", "Nonchalant", "Tranquil", "Still", "Flat"],
    "fear": ["Fear", "Scared", "Afraid", "Terrified", "Nervous", "Apprehensive", "Alarmed", "Worried", "Frightened",
             "Uneasy", "Petrified", "Dreadful", "Shaky", "Anxious", "Tense", "Horrified"]
}



@app.route('/')
def home():
    return render_template('homepage.html')


@app.route('/features')
def features():
    return render_template('features.html')

@app.route('/gallery')
def gallery():
    return render_template('gallery.html')

@app.route('/about_us')
def about_us():
    return render_template('about_us.html')

@app.route('/contact_us')
def contact_us():
    return render_template('contact_us.html')



from werkzeug.security import generate_password_hash, check_password_hash

@app.route('/forgotpassword', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()  # Ensure email format is consistent
        new_password = request.form['password']
        confirm_password = request.form['confirmPassword']

        # Validate input
        if not email:
            flash(" Email is required.", "error")
            return redirect(url_for('forgot_password'))

        if not new_password or not confirm_password:
            flash(" Please enter a new password.", "error")
            return redirect(url_for('forgot_password'))

        if new_password != confirm_password:
            flash(" Passwords do not match.", "error")
            return redirect(url_for('forgot_password'))

        if len(new_password) < 6:
            flash(" Password must be at least 6 characters long.", "error")
            return redirect(url_for('forgot_password'))

        # Check if user exists in MongoDB
        user = users_collection.find_one({"email": email})

        if user:
            hashed_password = generate_password_hash(new_password)

            #  Print hashed password to check if it’s being generated
            print(f" Hashed Password: {hashed_password}")

            #  Print user before updating
            print(f" User Before Update: {user}")

            update_result = users_collection.update_one(
                {"email": email},  # Find user by email
                {"$set": {"password": hashed_password}}  # Update password
            )

            #  Print update result
            print(f" Update Result: {update_result.modified_count} document(s) updated.")

            if update_result.modified_count == 1:
                flash(" Your password has been successfully reset. Please log in!", "success")
                return redirect(url_for('login'))
            else:
                flash("Password update failed. Try again.", "error")
        else:
            flash(" Email not found in the database.", "error")

    return render_template('forgotpassword.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']

        if users_collection.find_one({"username": username}):
            return render_template('signup.html', error="Username already exists!")

        if users_collection.find_one({"email": email}):
            return render_template('signup.html', error="Email already registered!")

        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        user_data = {"username": username, "email": email, "password": hashed_password.decode('utf-8')}
        users_collection.insert_one(user_data)

        return redirect(url_for('login'))

    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        if not username or not password:
            return jsonify({"success": False, "message": "Please enter both username and password."}), 400

        user = users_collection.find_one({"username": username})

        if user:
            stored_hashed_password = user['password']

            if isinstance(stored_hashed_password, str):
                stored_hashed_password = stored_hashed_password.encode('utf-8')

            if bcrypt.checkpw(password.encode('utf-8'), stored_hashed_password):
                session.permanent = True
                session['username'] = username

                return jsonify({"success": True, "message": "Login successful!"}), 200

        return jsonify({"success": False, "message": "Invalid username or password."}), 401

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))


@app.route('/button', methods=['GET', 'POST'])
def button():
    if 'username' not in session:
        return redirect(url_for('login'))

    if request.method == "POST":
        button_pressed = request.form.get("button")

        if button_pressed == "text":
            return redirect(url_for('text_emotion'))
        elif button_pressed == "facial":
            return redirect(url_for('facial_emotion'))
        elif button_pressed == "speech":
            return render_template("speech_emotion.html")

    return render_template("button.html")


@app.route("/facial_emotion", methods=["GET"])
def facial_emotion():
    if "username" not in session:
        return redirect(url_for("login"))
    stop_event.clear()
    threading.Thread(target=detect_facial_expression).start()
    return render_template("button.html", emotion="Detecting emotion...")

# Function for detecting facial emotion (Removed database storage)
def detect_facial_expression():
    cap = cv2.VideoCapture(0)
    cv2.namedWindow("Emotion Detector", cv2.WINDOW_NORMAL)
    cv2.setWindowProperty("Emotion Detector", cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    emotion_history = []
    history_length = 15
    confidence_threshold = 40

    while not stop_event.is_set():
        ret, frame = cap.read()
        if not ret:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(100, 100))

        for (x, y, w, h) in faces:
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            face_region = frame[y:y + h, x:x + w]
            try:
                result = DeepFace.analyze(face_region, actions=['emotion'], enforce_detection=False)
                emotions = result[0]['emotion']
                dominant_emotion = max(emotions, key=emotions.get)
                dominant_confidence = emotions[dominant_emotion]

                if dominant_confidence >= confidence_threshold:
                    emotion_history.append(dominant_emotion)
                    if len(emotion_history) > history_length:
                        emotion_history.pop(0)
                    stable_emotion = Counter(emotion_history).most_common(1)[0][0]

            except Exception:
                continue

            cv2.putText(frame, stable_emotion, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)

        cv2.imshow('Emotion Detector', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            stop_event.set()
            break

    cap.release()
    cv2.destroyAllWindows()


def simple_emotion_classifier(text):
    text = text.lower()
    matched_emotions = []
    for emotion, keywords in emotion_keywords.items():
        for keyword in keywords:
            if keyword.lower() in text:
                matched_emotions.append(emotion)

    if matched_emotions:
        return max(set(matched_emotions), key=matched_emotions.count)
    else:
        return get_sentiment(text)






@app.route("/text_emotion", methods=["POST", "GET"])
def text_emotion():
    if "username" not in session:
        return redirect(url_for("login"))

    emotion = None
    emoji = None

    if request.method == "POST":
        user_input = request.form["text"]
        emotion = simple_emotion_classifier(user_input)
        emoji = get_emoji(emotion) if emotion else None

        # Store in MongoDB
        text_emotions_collection.insert_one({
            "username": session["username"],  # Save user's identity
            "text": user_input,
            "emotion": emotion,
            "timestamp": datetime.utcnow()
        })

    return render_template("design1.html", emotion=emotion, emoji=emoji)


def get_emoji(emotion):
    emoji_dict = {"happy": "😊",
                  "sad": "😞",
                  "neutral": "😐",
                  "surprise": "😲",
                  "angry": "😡",
                  "fear": "😨",
                  "positive": "🙂",
                  "negative": "😞",
                 }
    return emoji_dict.get(emotion, "😶")


@app.route('/speech', methods=['GET', 'POST'])
def speech_emotion():
    if request.method == 'POST':
        emotion, recognized_text = detect_speech_emotion()
        speech_emotions_collection.insert_one({
            "username": session.get("username", "Guest"),
            "text": recognized_text,
            "emotion": emotion,
            "timestamp": datetime.utcnow()
        })
        return render_template('speech_emotion.html', emotion=emotion, text=recognized_text)

    return render_template('speech_emotion.html', emotion=None, text=None)



def tone_based_emotion_classifier(audio_data):
    y, sr = librosa.load(audio_data, sr=None)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    pitch, mag = librosa.core.piptrack(y=y, sr=sr)
    avg_mfcc = np.mean(mfcc)
    avg_pitch = np.mean(pitch[pitch > 0]) if np.any(pitch > 0) else 0
    energy = np.mean(librosa.feature.rms(y=y))

    if avg_pitch > 250 and energy > 0.05:
        return "happy"
    elif avg_pitch < 120 and energy < 0.02:
        return "sad"
    elif avg_pitch < 150 and energy < 0.03:
        return "neutral"
    elif avg_pitch > 200 and energy < 0.04:
        return "surprise"
    elif avg_pitch < 100 and energy > 0.06:
        return "angry"
    elif avg_pitch < 120 and energy > 0.04:
        return "fear"
    else:
        return "neutral"

if __name__ == "__main__":
    webbrowser.open("http://127.0.0.1:5000/")
    app.run(debug=True, host="0.0.0.0", port=5000)

