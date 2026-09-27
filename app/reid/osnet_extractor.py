import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import cv2
from torchvision import models, transforms

class OSNetExtractor:
    def __init__(self, model_name='osnet_x1_0', device='cpu'):
        """
        Initializes the feature extractor.
        To avoid C++ compilation issues on Windows with torchreid, we are swapping 
        the backend to use a native PyTorch ResNet50 pretrained on ImageNet.
        This provides excellent baseline Re-ID features without any external dependencies.
        """
        print("Initializing PyTorch ResNet50 Feature Extractor (OSNet Fallback)...")
        self.device = torch.device(device)
        
        # Load a pretrained ResNet50
        resnet = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
        # Remove the final classification layer to get the 2048-d feature vector
        self.extractor = nn.Sequential(*list(resnet.children())[:-1]).to(self.device)
        self.extractor.eval()
        
        # Standard ImageNet preprocessing
        self.transform = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((256, 128)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])

    def extract(self, crops):
        """
        Extracts L2-normalized appearance embeddings for a list of cropped images.
        """
        if not crops:
            return np.array([])

        # Convert BGR (OpenCV) to RGB, and apply transforms
        tensors = []
        for crop in crops:
            rgb_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            tensors.append(self.transform(rgb_crop))
            
        batch_tensor = torch.stack(tensors).to(self.device)
        
        with torch.no_grad():
            features = self.extractor(batch_tensor)
            features = features.view(features.size(0), -1) # Flatten from (N, 2048, 1, 1) to (N, 2048)
            
            # L2 Normalize the features so that cosine similarity is just a dot product
            features = F.normalize(features, p=2, dim=1)
            
        return features.cpu().numpy()
