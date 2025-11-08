from django.db import models
import json

class CustomUser(models.Model):
    username = models.CharField(max_length=100, unique=True)
    face_embedding = models.TextField()  # Store face embedding as JSON
    email = models.EmailField(unique=True, null=True, blank=True)
    phone = models.CharField(max_length=15, null=True, blank=True)

    def __str__(self):
        return self.username
    
    def set_face_embedding(self, embedding):
        """Store face embedding as JSON string"""
        self.face_embedding = json.dumps(embedding)
    
    def get_face_embedding(self):
        """Retrieve face embedding from JSON string"""
        if self.face_embedding:
            return json.loads(self.face_embedding)
        return None