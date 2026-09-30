# Technology Stack and Architecture Rationale (V1)

With the completion of the Baseline V1 pipeline, this document outlines the core technologies we adopted, how they were integrated, why we chose them, and how we plan to scale them in future versions (V2/V3).

---

## 1. Machine Learning & Computer Vision

### **Ultralytics YOLOv8**
- **How we used it**: Acts as our core Person Detector. We extract bounding boxes for people (class `0`) from raw video frames.
- **Why we selected it**: YOLOv8 strikes the perfect balance between inference speed and accuracy. The Ultralytics Python API is incredibly developer-friendly, making integration seamless compared to older object detection frameworks.
- **Scaling in V2/V3**: We can scale by exporting the model to TensorRT or ONNX for accelerated GPU inference. If accuracy drops in crowded scenes, we can easily swap to YOLOv10 or fine-tune the model on campus-specific datasets.

### **BYTETrack**
- **How we used it**: Solves the Multi-Object Tracking (MOT) problem *locally* per camera. It takes YOLOv8 detections and assigns local track IDs to group frames of the same person.
- **Why we selected it**: BYTETrack is a state-of-the-art "tracking-by-detection" algorithm. It explicitly handles low-confidence detections (occlusions) without needing an expensive secondary ReID model *during* the local tracking phase, saving immense compute.
- **Scaling in V2/V3**: If tracking through severe occlusions becomes problematic, we can upgrade the tracker to BoT-SORT or StrongSORT, which blend motion modeling with appearance features.

### **Torchreid (OSNet)**
- **How we used it**: Serves as our feature extractor. We crop the best images from the BYTETrack tracklets and pass them through OSNet to generate 512-dimensional vector embeddings representing the person's visual appearance.
- **Why we selected it**: OSNet (Omni-Scale Network) is specifically architected for Person ReID. It inherently captures both local (clothing logos) and global (shirt color) features. `torchreid` provides pre-trained models that generalize exceptionally well without retraining.
- **Scaling in V2/V3**: We plan to fine-tune the OSNet model specifically on our campus datasets. For extreme scaling, we might transition to a Vision Transformer (ViT) based ReID model to capture even more complex spatial relationships.

---

## 2. Backend & Data Infrastructure

### **PostgreSQL + `pgvector`**
- **How we used it**: The central nervous system of the project. It stores all relational data (topologies, camera metadata, tracklets) AND performs high-speed semantic similarity searches on our OSNet vectors to associate identities across cameras.
- **Why we selected it**: Combining standard relational data with vector embeddings in a single database prevents "split-brain" architecture (e.g., using Postgres alongside Pinecone or Milvus). `pgvector` allows us to run exact Cosine Distance queries natively in SQL.
- **Scaling in V2/V3**: As the dataset grows to millions of embeddings, we can implement HNSW (Hierarchical Navigable Small World) or IVFFlat indexes in `pgvector` to achieve sub-millisecond approximate nearest neighbor (ANN) search.

### **FastAPI & SQLAlchemy**
- **How we used it**: Provides the HTTP ingestion API and ORM (Object-Relational Mapping). The pipeline uses SQLAlchemy models to easily construct and commit complex queries without writing raw SQL.
- **Why we selected it**: FastAPI is lightning fast, native asynchronous, and self-documenting. SQLAlchemy provides type-safe database interactions and integrates perfectly with Alembic for schema migrations.
- **Scaling in V2/V3**: Currently, our pipeline hits the database directly or synchronously via API. In V3, FastAPI will serve as a microservice gateway handling concurrent ingest streams from multiple edge devices.

---

## 3. User Interface & Data Visualization

### **Streamlit**
- **How we used it**: Provides a rapid, interactive dashboard that queries the PostgreSQL database to render Global Identities and their synchronized camera crops.
- **Why we selected it**: Building a React/Vue frontend would have significantly slowed down algorithm development. Streamlit allows data scientists and backend engineers to build highly interactive, data-driven web apps using pure Python.
- **Scaling in V2/V3**: Streamlit is perfect for POCs and demonstrations. For a full production rollout with multi-tenant authentication and sub-second video streaming, the frontend would eventually be migrated to Next.js or React, communicating with our FastAPI backend.

---

## 4. Architectural Scaling Roadmap (V2 & V3)

While V1 operates on an **Offline Batch Processing** paradigm, the technologies we selected are primed for enterprise scaling.

1. **Streaming Architecture (Kafka/RabbitMQ)**: 
   - Moving from batch scripts to real-time processing. Camera frames will be pushed to a message broker, processed by scalable YOLO/BYTETrack worker nodes, and pushed to the database asynchronously.
2. **Graph Neural Networks (GNN)**: 
   - V1 associates people strictly via visual cosine distance. V2 will introduce topology awareness, modeling the cameras as nodes in a graph. We will implement algorithms to reject visually identical matches if they violate the physics of the camera network (e.g., a person travelling 500 meters in 2 seconds).
3. **Edge Computing**: 
   - Instead of processing all video centrally, YOLO detection and BYTETrack will be pushed to edge devices (e.g., NVIDIA Jetson). The edge will only transmit the cropped bounding boxes and metadata to the central server for OSNet embedding, drastically reducing network bandwidth.
