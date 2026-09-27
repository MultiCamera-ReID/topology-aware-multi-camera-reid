import numpy as np

class ReIDMatcher:
    def __init__(self, threshold=0.5):
        """
        Initializes the cross-camera matcher.
        Args:
            threshold (float): Minimum cosine similarity score to consider a match valid.
                               Scores range from -1 (opposite) to 1 (identical).
        """
        self.threshold = threshold

    def compute_similarity(self, query_features, gallery_features):
        """
        Computes the cosine similarity matrix between query and gallery features.
        Assumes features are already L2-normalized.
        
        Args:
            query_features (np.ndarray): Shape (N, D), where N is number of queries.
            gallery_features (np.ndarray): Shape (M, D), where M is number of gallery items.
            
        Returns:
            np.ndarray: Shape (N, M) similarity matrix.
        """
        if len(query_features) == 0 or len(gallery_features) == 0:
            return np.array([])
            
        # Since features are L2 normalized, cosine similarity is just the dot product
        similarity_matrix = np.dot(query_features, gallery_features.T)
        return similarity_matrix

    def match(self, query_dict, gallery_dict, top_k=3):
        """
        Finds the top-K matches in the gallery for each query track.
        
        Args:
            query_dict (dict): {track_id: embedding_vector} from Camera 1.
            gallery_dict (dict): {track_id: embedding_vector} from Camera 2.
            top_k (int): Number of top matches to return per query.
            
        Returns:
            dict: {query_id: [{'match_id': int, 'score': float}, ...]}
        """
        if not query_dict or not gallery_dict:
            return {}

        query_ids = list(query_dict.keys())
        query_feats = np.array([query_dict[qid] for qid in query_ids])

        gallery_ids = list(gallery_dict.keys())
        gallery_feats = np.array([gallery_dict[gid] for gid in gallery_ids])

        sim_matrix = self.compute_similarity(query_feats, gallery_feats)
        
        results = {}
        for i, qid in enumerate(query_ids):
            scores = sim_matrix[i]
            
            # Get indices of the highest scores (sorted descending)
            best_indices = np.argsort(scores)[::-1]
            
            matches = []
            for idx in best_indices[:top_k]:
                score = float(scores[idx])
                if score >= self.threshold:
                    matches.append({
                        'match_id': gallery_ids[idx],
                        'score': score
                    })
                    
            results[qid] = matches
            
        return results
