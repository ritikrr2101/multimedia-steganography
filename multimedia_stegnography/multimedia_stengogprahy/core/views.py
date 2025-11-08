import os
import random
import base64
import hashlib
import cv2
import numpy as np
import json
import tempfile
from deepface import DeepFace
from django.shortcuts import render, redirect
from django.http import HttpResponse, FileResponse, JsonResponse
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.mail import send_mail
from .models import CustomUser
from .forms import RegisterForm, LoginForm
from cryptography.fernet import Fernet

# Directory for encrypted files
ENCRYPTED_DIR = os.path.join(settings.MEDIA_ROOT, "encrypted")
os.makedirs(ENCRYPTED_DIR, exist_ok=True)

def landing_view(request):
    return render(request, "landing.html")

def register_view(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            # Don't save to database yet, store in session
            request.session['pending_user'] = {
                'username': form.cleaned_data['username'],
                'email': form.cleaned_data['email'],
                'phone': form.cleaned_data['phone']
            }
            return redirect('capture_face_register')
    else:
        form = RegisterForm()
    return render(request, "register.html", {"form": form})

def capture_face_register(request):
    if request.method == "POST":
        image_data = request.POST.get('image_data')
        
        if image_data:
            try:
                # Convert base64 image data to numpy array
                image_data = image_data.split(',')[1]
                image_bytes = base64.b64decode(image_data)
                nparr = np.frombuffer(image_bytes, np.uint8)
                image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                
                # Use DeepFace to get face embedding
                try:
                    embedding_objs = DeepFace.represent(
                        img_path=image, 
                        model_name='Facenet', 
                        enforce_detection=True,
                        detector_backend='opencv'
                    )
                    
                    if len(embedding_objs) == 0:
                        return JsonResponse({'success': False, 'error': 'No face detected'})
                    elif len(embedding_objs) > 1:
                        return JsonResponse({'success': False, 'error': 'Multiple faces detected'})
                    else:
                        embedding = embedding_objs[0]['embedding']
                        pending_user = request.session.get('pending_user')
                        if pending_user:
                            # Create and save user with face embedding
                            user = CustomUser(
                                username=pending_user['username'],
                                email=pending_user['email'],
                                phone=pending_user['phone']
                            )
                            user.set_face_embedding(embedding)
                            user.save()
                            
                            del request.session['pending_user']
                            return JsonResponse({'success': True, 'redirect': '/login/'})
                            
                except Exception as e:
                    if "Face could not be detected" in str(e):
                        return JsonResponse({'success': False, 'error': 'No face detected. Please ensure your face is clearly visible.'})
                    else:
                        return JsonResponse({'success': False, 'error': f'Face detection error: {str(e)}'})
                    
            except Exception as e:
                return JsonResponse({'success': False, 'error': str(e)})
        
        return JsonResponse({'success': False, 'error': 'Invalid image data'})
    
    return render(request, "capture_face_register.html")

def login_view(request):
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data["username"]
            request.session['login_username'] = username
            return redirect('capture_face_login')
    else:
        form = LoginForm()
    return render(request, "login.html", {"form": form})

def capture_face_login(request):
    if request.method == "POST":
        image_data = request.POST.get('image_data')
        username = request.session.get('login_username')
        
        if image_data and username:
            try:
                # Convert base64 image data to numpy array
                image_data = image_data.split(',')[1]
                image_bytes = base64.b64decode(image_data)
                nparr = np.frombuffer(image_bytes, np.uint8)
                image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                
                # Get the stored user and their embedding
                try:
                    user = CustomUser.objects.get(username=username)
                    stored_embedding = user.get_face_embedding()
                    
                    if stored_embedding is None:
                        return JsonResponse({'success': False, 'error': 'No face registered for this user'})
                    
                    # Create a temporary reference image from stored embedding
                    # For DeepFace verification, we need to compare two images
                    # Since we only have embedding, we'll use a different approach
                    
                    # Save current image to temporary file
                    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_file:
                        cv2.imwrite(temp_file.name, image)
                        temp_image_path = temp_file.name
                    
                    try:
                        # We need to compare with a reference image from the same user
                        # For now, we'll use a different approach - recreate embedding and compare manually
                        current_embedding_objs = DeepFace.represent(
                            img_path=image,
                            model_name='Facenet',
                            enforce_detection=True,
                            detector_backend='opencv'
                        )
                        
                        if len(current_embedding_objs) == 0:
                            return JsonResponse({'success': False, 'error': 'No face detected in current image'})
                        
                        current_embedding = current_embedding_objs[0]['embedding']
                        
                        # Calculate cosine similarity manually
                        from sklearn.metrics.pairwise import cosine_similarity
                        similarity = cosine_similarity([current_embedding], [stored_embedding])[0][0]
                        
                        # Set threshold for face recognition
                        if similarity > 0.6:  # Adjust this threshold as needed
                            request.session["user_id"] = user.id
                            if 'login_username' in request.session:
                                del request.session['login_username']
                            return JsonResponse({'success': True, 'redirect': '/dashboard/'})
                        else:
                            return JsonResponse({'success': False, 'error': f'Face not recognized (similarity: {similarity:.2f})'})
                            
                    except Exception as e:
                        return JsonResponse({'success': False, 'error': f'Verification failed: {str(e)}'})
                    finally:
                        # Clean up temporary file
                        if os.path.exists(temp_image_path):
                            os.unlink(temp_image_path)
                    
                except CustomUser.DoesNotExist:
                    return JsonResponse({'success': False, 'error': 'User not found'})
                    
            except Exception as e:
                return JsonResponse({'success': False, 'error': str(e)})
        
        return JsonResponse({'success': False, 'error': 'Invalid image data or username'})
    
    return render(request, "capture_face_login.html")

def logout_view(request):
    request.session.flush()
    return redirect("landing")

def verify_face_for_action(request):
    """Verify face for encryption/decryption actions"""
    if request.method == "POST":
        image_data = request.POST.get('image_data')
        user_id = request.session.get('user_id')
        
        if image_data and user_id:
            try:
                # Convert base64 image data to numpy array
                image_data = image_data.split(',')[1]
                image_bytes = base64.b64decode(image_data)
                nparr = np.frombuffer(image_bytes, np.uint8)
                image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                
                # Get the stored user and their embedding
                try:
                    user = CustomUser.objects.get(id=user_id)
                    stored_embedding = user.get_face_embedding()
                    
                    if stored_embedding is None:
                        return JsonResponse({'success': False, 'error': 'No face registered for this user'})
                    
                    # Save current image to temporary file
                    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_file:
                        cv2.imwrite(temp_file.name, image)
                        temp_image_path = temp_file.name
                    
                    try:
                        # Get embedding from current image
                        current_embedding_objs = DeepFace.represent(
                            img_path=image,
                            model_name='Facenet',
                            enforce_detection=True,
                            detector_backend='opencv'
                        )
                        
                        if len(current_embedding_objs) == 0:
                            return JsonResponse({'success': False, 'error': 'No face detected'})
                        
                        current_embedding = current_embedding_objs[0]['embedding']
                        
                        # Calculate cosine similarity
                        from sklearn.metrics.pairwise import cosine_similarity
                        similarity = cosine_similarity([current_embedding], [stored_embedding])[0][0]
                        
                        # Set threshold for face verification
                        if similarity > 0.6:
                            # Store verification in session for a short time
                            request.session['face_verified'] = True
                            request.session['face_verified_time'] = str(np.datetime64('now'))
                            return JsonResponse({'success': True, 'message': 'Face verified successfully'})
                        else:
                            return JsonResponse({'success': False, 'error': f'Face verification failed (similarity: {similarity:.2f})'})
                            
                    except Exception as e:
                        return JsonResponse({'success': False, 'error': f'Face verification failed: {str(e)}'})
                    finally:
                        # Clean up temporary file
                        if os.path.exists(temp_image_path):
                            os.unlink(temp_image_path)
                    
                except CustomUser.DoesNotExist:
                    return JsonResponse({'success': False, 'error': 'User not found'})
                    
            except Exception as e:
                return JsonResponse({'success': False, 'error': str(e)})
        
        return JsonResponse({'success': False, 'error': 'Invalid image data'})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})

def is_face_verified(request):
    """Check if face verification is still valid (within 2 minutes)"""
    face_verified = request.session.get('face_verified', False)
    verified_time = request.session.get('face_verified_time')
    
    if face_verified and verified_time:
        try:
            # Check if verification is within 2 minutes
            verified_dt = np.datetime64(verified_time)
            current_dt = np.datetime64('now')
            time_diff = (current_dt - verified_dt).astype('timedelta64[s]').astype(int)
            
            if time_diff <= 120:  # 2 minutes
                return True
        except:
            pass
    
    # Clear expired verification
    request.session['face_verified'] = False
    return False

def dashboard_view(request):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("login")
    user = CustomUser.objects.get(id=user_id)
    context = {"user": user, "message": ""}

    if request.method == "POST":
        action = request.POST.get("action")
        uploaded_file = request.FILES.get("file")
        key_input = request.POST.get("key", None)
        receiver_email = request.POST.get("receiver_email", "")
        use_face_auth = request.POST.get("use_face_auth") == "on"  # Check if face auth is enabled
        fs = FileSystemStorage(location=settings.MEDIA_ROOT)

        # ENCRYPT FILE
        if action == "encrypt" and uploaded_file:
            # Check face authentication if enabled
            if use_face_auth and not is_face_verified(request):
                context["message"] = "Face authentication required for encryption. Please verify your face first."
                # List encrypted files in the directory
                encrypted_files = []
                if os.path.exists(ENCRYPTED_DIR):
                    encrypted_files = os.listdir(ENCRYPTED_DIR)
                context["encrypted_files"] = encrypted_files
                return render(request, "dashboard.html", context)

            # Generate numeric key (9 digits)
            numeric_key = str(random.randint(100000000, 999999999))
            # Convert numeric key to Fernet-compatible key
            fernet_key = base64.urlsafe_b64encode(hashlib.sha256(numeric_key.encode()).digest())
            fernet = Fernet(fernet_key)

            filename = fs.save(uploaded_file.name, uploaded_file)
            filepath = fs.path(filename)

            # Read file as binary and encrypt
            with open(filepath, "rb") as f:
                file_data = f.read()
            
            encrypted_data = fernet.encrypt(file_data)

            # Save encrypted file with .enc extension
            encrypted_filename = uploaded_file.name + ".enc"
            encrypted_path = os.path.join(ENCRYPTED_DIR, encrypted_filename)
            with open(encrypted_path, "wb") as f:
                f.write(encrypted_data)
            
            # Remove original file
            os.remove(filepath)

            # Send key to both sender and receiver
            email_sent_to = []
            
            # Send to current user if they have email
            if user.email:
                try:
                    send_mail(
                        subject="Your File Encryption Key",
                        message=f"Hello {user.username},\n\nYour file '{uploaded_file.name}' has been encrypted.\nEncryption Key: {numeric_key}\n\nEncrypted filename: {encrypted_filename}\n\nKeep this key safe to decrypt your file later.",
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[user.email],
                        fail_silently=False,
                    )
                    email_sent_to.append(user.email)
                except Exception as e:
                    context["message"] = f"File encrypted! But email to you failed: {str(e)}"

            # Send to receiver if specified
            if receiver_email:
                try:
                    send_mail(
                        subject="File Encryption Key Shared With You",
                        message=f"Hello,\n\n{user.username} has shared an encrypted file with you.\n\nFile: '{uploaded_file.name}'\nEncryption Key: {numeric_key}\nEncrypted filename: {encrypted_filename}\n\nUse this key to decrypt the file when needed.",
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[receiver_email],
                        fail_silently=False,
                    )
                    email_sent_to.append(receiver_email)
                except Exception as e:
                    if context["message"]:
                        context["message"] += f" And email to receiver failed: {str(e)}"
                    else:
                        context["message"] = f"File encrypted! But email to receiver failed: {str(e)}"

            # Success message
            if not context["message"]:
                if email_sent_to:
                    emails_list = " and ".join(email_sent_to)
                    context["message"] = f"File encrypted! Key sent to: {emails_list}"
                else:
                    context["message"] = f"File encrypted! Key: {numeric_key} (Note: Save this key securely)"

        # DECRYPT FILE
        elif action == "decrypt" and uploaded_file and key_input:
            # Check face authentication if enabled
            if use_face_auth and not is_face_verified(request):
                context["message"] = "Face authentication required for decryption. Please verify your face first."
                # List encrypted files in the directory
                encrypted_files = []
                if os.path.exists(ENCRYPTED_DIR):
                    encrypted_files = os.listdir(ENCRYPTED_DIR)
                context["encrypted_files"] = encrypted_files
                return render(request, "dashboard.html", context)

            try:
                # Convert numeric key input to Fernet key
                fernet_key = base64.urlsafe_b64encode(hashlib.sha256(key_input.encode()).digest())
                fernet = Fernet(fernet_key)
                
                # Read uploaded file data
                file_data = uploaded_file.read()
                
                # Decrypt the data
                decrypted_data = fernet.decrypt(file_data)

                # Remove .enc extension for download filename
                if uploaded_file.name.endswith('.enc'):
                    original_name = uploaded_file.name[:-4]  # Remove .enc
                else:
                    original_name = uploaded_file.name + "_decrypted"

                # Return decrypted file as download
                response = HttpResponse(decrypted_data, content_type='application/octet-stream')
                response['Content-Disposition'] = f'attachment; filename="{original_name}"'
                return response
                
            except Exception as e:
                context["message"] = f"Decryption failed: {str(e)}"

    # List encrypted files in the directory
    encrypted_files = []
    if os.path.exists(ENCRYPTED_DIR):
        encrypted_files = os.listdir(ENCRYPTED_DIR)
    
    context["encrypted_files"] = encrypted_files
    return render(request, "dashboard.html", context)

def download_file(request, filename):
    """Download encrypted file"""
    filepath = os.path.join(ENCRYPTED_DIR, filename)
    if os.path.exists(filepath):
        return FileResponse(open(filepath, "rb"), as_attachment=True, filename=filename)
    else:
        return HttpResponse("File not found")