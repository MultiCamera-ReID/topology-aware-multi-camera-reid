import torch
import cv2
import numpy as np
import yaml
from pathlib import Path
from torchvision import transforms
import torchreid

from app.processing.selection import Observation
from app.core.domain import Frame

class OSNetExtractor:
    def __init__(self, config_path: str = "configs/models.yaml"):
        config_path_obj = Path(config_path)
        if not config_path_obj.is_absolute():
            project_root = Path(__file__).resolve().parent.parent.parent
            config_path_obj = project_root / config_path
            
        with open(config_path_obj, "r") as f:
            config = yaml.safe_load(f)
            
        reid_config = config.get("reid", {})
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        # Load OSNet model
        self.model = torchreid.models.build_model(
            name='osnet_x1_0',
            num_classes=1000,
            loss='softmax',
            pretrained=True
        )
        self.model.eval()
        self.model.to(self.device)
        
        self.transform = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((256, 128)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])
        
        self.model_version = reid_config.get("version", "v1")
        self.preprocessing_version = "v1"
        self.embedding_dimension = reid_config.get("embedding_dimension", 512)

    @torch.no_grad()
    def extract(self, obs: Observation) -> np.ndarray:
        # Convert BGR (OpenCV) to RGB
        img_rgb = cv2.cvtColor(obs.crop_image, cv2.COLOR_BGR2RGB)
        
        img_tensor = self.transform(img_rgb).unsqueeze(0).to(self.device)
        
        features = self.model(img_tensor)
        
        # Normalize features
        features = torch.nn.functional.normalize(features, p=2, dim=1)
        
        return features.cpu().numpy().flatten()
