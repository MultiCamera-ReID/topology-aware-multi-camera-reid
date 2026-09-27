import numpy as np

class ByteTrackerAdapter:
    def __init__(self, track_thresh=0.5, track_buffer=30, match_thresh=0.8):
        """
        Initializes the ByteTracker adapter.
        Since we want to keep detection and tracking decoupled, we use the 
        lapx/ultralytics tracker engine internally, but we feed it manual detections.
        """
        try:
            # We use the built-in BYTETracker from ultralytics to save rewriting it
            from ultralytics.trackers.byte_tracker import BYTETracker
            
            # Create a mock args object for the tracker config
            class TrackerArgs:
                def __init__(self):
                    self.track_high_thresh = track_thresh
                    self.track_low_thresh = 0.1
                    self.new_track_thresh = track_thresh
                    self.track_buffer = track_buffer
                    self.match_thresh = match_thresh
                    self.gmc_method = 'sparseOptFlow' # dummy
                    self.fuse_score = False
                    self.tracker_type = 'bytetrack'
            
            self.tracker = BYTETracker(args=TrackerArgs())
        except ImportError:
            raise ImportError("Could not import BYTETracker from ultralytics. Make sure ultralytics is installed.")

    def update(self, detections, frame_image=None):
        """
        Updates the tracker with new detections.
        
        Args:
            detections (list of dict): Detections from YoloDetector.
                                       Each dict has 'bbox' [x1,y1,x2,y2], 'conf', 'class_id'
            frame_image (np.ndarray): Optional frame image, sometimes used by trackers.
            
        Returns:
            list of dict: Active tracks in the format:
                          {'track_id': int, 'bbox': [x1,y1,x2,y2], 'conf': float}
        """
        if len(detections) == 0:
            # If no detections, just pass an empty tensor to update tracker state
            import torch
            empty_dets = torch.empty((0, 6))
            tracks = self.tracker.update(empty_dets, frame_image)
        else:
            import torch
            # Convert our detections back to the tensor format expected by the tracker: 
            # [x1, y1, x2, y2, conf, cls]
            det_arrays = []
            for d in detections:
                det_arrays.append([
                    d['bbox'][0], d['bbox'][1], d['bbox'][2], d['bbox'][3], 
                    d['conf'], d['class_id']
                ])
            
            det_tensor = torch.tensor(det_arrays, dtype=torch.float32)
            
            from ultralytics.engine.results import Boxes
            # Wrap the tensor in a Boxes object expected by ultralytics BYTETracker
            orig_shape = frame_image.shape[:2] if frame_image is not None else (1080, 1920)
            det_boxes = Boxes(det_tensor, orig_shape)
            
            # BYTETracker update returns a list of STrack objects
            tracks = self.tracker.update(det_boxes, frame_image)
            
        # Format the output cleanly for our pipeline
        active_tracks = []
        if len(tracks) > 0:
            for t in tracks:
                # t is usually a numpy array: [x1, y1, x2, y2, track_id, conf, cls]
                active_tracks.append({
                    'track_id': int(t[4]),
                    'bbox': [int(t[0]), int(t[1]), int(t[2]), int(t[3])],
                    'conf': float(t[5]) if len(t) > 5 else 1.0
                })
            
        return active_tracks
