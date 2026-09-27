# Multi-Camera Re-ID Demo 1: Environment Setup Guide

This guide provides step-by-step instructions for setting up the exact Python environment required to run **Demo 1** of the Multi-Camera Re-ID pipeline on Windows. 

Because computer vision pipelines can suffer from C++ DLL errors, GPU mismatch issues, and NumPy 2.0 breaking changes, this guide uses highly specific pinned versions and CPU-bound PyTorch to ensure the demo works flawlessly out of the box on **any** machine (no dedicated GPU required).

---

## 1. Prerequisites
Ensure you have **Python 3.10 or 3.11** installed on your system.
*(Note: Do not use Python 3.12+, as some legacy dependencies may fail to build).*

Verify your version in PowerShell:
```powershell
python --version
```

## 2. Create the Virtual Environment
Navigate to the root directory of the project (`topology-aware-multi-camera-reid`) in PowerShell and create an isolated virtual environment:

```powershell
# Create the virtual environment
python -m venv venv

# Activate the virtual environment
.\venv\Scripts\activate
```
*You should now see `(venv)` at the beginning of your terminal prompt.*

## 3. Core Installations (Order is Important!)

### Step 3a: Install PyTorch (CPU Version)
To completely avoid `[WinError 1114] DLL initialization failed` and CUDA driver issues on random laptops, we install the CPU-only version of PyTorch:

```powershell
pip install torch==2.2.2 torchvision==0.17.2 --index-url https://download.pytorch.org/whl/cpu
```

### Step 3b: Install Computer Vision & UI Dependencies
Next, we install YOLOv8 (ultralytics), OpenCV, and Streamlit. 

**CRITICAL:** We strictly pin `numpy==1.26.4` and `opencv-python==4.9.0.80`. Using newer versions (NumPy 2.0+) will cause fatal crashes when running ByteTrack and YOLO due to ABI mismatches.

```powershell
pip install ultralytics streamlit
pip install numpy==1.26.4 opencv-python==4.9.0.80
```

*(You can verify the setup worked correctly by running `pip list` and checking that NumPy is exactly 1.26.4).*

---

## 4. Running the Demo!

Now that the environment is perfectly configured, you can run the two stages of the demo.

### Stage 1: Run the AI Pipeline
This script runs YOLOv8 for detection, ByteTrack for tracking, and our ResNet-50 OSNet fallback for Re-ID feature extraction. It computes cosine similarities to match people across `cam1.mp4` and `cam2.mp4`.

Ensure you are in the project root with the `(venv)` activated, then run:
```powershell
python scripts/processing/run_pipeline.py
```
*Wait for this to finish. It will download the ResNet-50 weights automatically if it is the first time running. Once complete, it saves the output to `data/processed/demo1_results.json`.*

### Stage 2: Launch the UI Dashboard
With the data generated, you can launch the Streamlit dashboard to view the cross-camera matching results.

```powershell
streamlit run app/ui/streamlit_app.py
```
*This will open a local web server (usually `http://localhost:8501`) in your browser showing the identity mappings and confidence scores!*
