import numpy as np
from pathlib import Path

class LutEngine:
    def __init__(self):
        self.lut_size = 0
        self.domain_min = np.array([0.0, 0.0, 0.0], dtype=np.float32)
        self.domain_max = np.array([1.0, 1.0, 1.0], dtype=np.float32)
        self.table = None  # Shape: (size, size, size, 3)
        self.name = "Unknown"

    def load_cube(self, filepath: str):
        """
        Parses a standard Adobe .cube file.
        Supports: LUT_3D_SIZE, DOMAIN_MIN, DOMAIN_MAX, TITLE.
        Ignores: Comments (#), unknown keywords.
        """
        path = Path(filepath)
        self.name = path.stem
        
        lines = []
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()

        data_lines = []
        in_data_section = False
        
        # Pre-process lines to handle headers and isolate data
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            parts = line.split()
            keyword = parts[0].upper()

            if not in_data_section:
                # Header parsing
                if keyword == 'TITLE':
                    self.name = line[5:].strip().strip('"')
                elif keyword == 'LUT_3D_SIZE':
                    self.lut_size = int(parts[1])
                elif keyword == 'DOMAIN_MIN':
                    self.domain_min = np.array([float(x) for x in parts[1:4]], dtype=np.float32)
                elif keyword == 'DOMAIN_MAX':
                    self.domain_max = np.array([float(x) for x in parts[1:4]], dtype=np.float32)
                elif keyword == 'LUT_1D_SIZE':
                     raise ValueError("1D LUTs are not supported yet.")
                else:
                    # Check if this looks like data (3 floats)
                    try:
                        if len(parts) == 3:
                            [float(p) for p in parts]
                            # If we reached here, it's likely the start of data
                            in_data_section = True
                            data_lines.append(parts)
                    except ValueError:
                        pass # Ignore unknown headers
            else:
                # We are in data section, strictly capture data
                if len(parts) == 3:
                    data_lines.append(parts)

        if self.lut_size == 0:
            raise ValueError(f"Invalid .cube file: LUT_3D_SIZE not found in {filepath}")

        expected_points = self.lut_size ** 3
        if len(data_lines) != expected_points:
             raise ValueError(f"Data size mismatch. Expected {expected_points} entries, found {len(data_lines)}.")

        # Convert to numpy array
        # .cube format is usually R varies fastest, then G, then B.
        # So the flat list maps to (B, G, R) in terms of loops, or C-order if we reshape correctly.
        # Standard: Loop B (outer), Loop G, Loop R (inner).
        flat_data = np.array(data_lines, dtype=np.float32)
        
        # Reshape to (size, size, size, 3)
        # Note on axis order: The standard says:
        # for b = 0 to N-1:
        #   for g = 0 to N-1:
        #     for r = 0 to N-1:
        #       write r, g, b
        # So reshaping strictly in C-order (default) gives us indices [b, g, r]
        self.table = flat_data.reshape((self.lut_size, self.lut_size, self.lut_size, 3))

    def apply(self, image: np.ndarray) -> np.ndarray:
        """
        Applies the 3D LUT to an RGB image using trilinear interpolation.
        
        Args:
            image: Numpy array of shape (H, W, 3), dtype uint8 or float.
                   If uint8, assumes range 0-255.
                   If float, assumes range 0.0-1.0 (unless domain_min/max dictate otherwise).
        
        Returns:
            Processed image as uint8 (0-255).
        """
        if self.table is None:
            raise RuntimeError("LUT not loaded.")

        # Ensure input is float32 for calculation
        img = image.astype(np.float32)
        
        # Normalize to 0.0 - 1.0 if input was uint8
        if image.dtype == np.uint8:
            img /= 255.0
        
        # Handle Domain (Map input color space to LUT domain 0.0-1.0)
        # formula: (x - min) / (max - min)
        domain_range = self.domain_max - self.domain_min
        # Avoid division by zero
        domain_range[domain_range == 0] = 1.0 
        
        img = (img - self.domain_min) / domain_range
        
        # Clamp to 0.0 - 1.0
        img = np.clip(img, 0.0, 1.0)
        
        # Map to LUT index space (0 to size-1)
        scale = self.lut_size - 1
        img_scaled = img * scale
        
        # Calculate lower and upper indices
        # We need indices for [B, G, R] lookup because our table is shaped [b, g, r]
        # But input img is [R, G, B]. 
        # So: input Red channel -> maps to last axis (index 2)
        #     input Green channel -> maps to middle axis (index 1)
        #     input Blue channel -> maps to first axis (index 0)
        
        # Let's organize coordinates to match table shape [B, G, R]
        # img_scaled is (H, W, 3) where 3 is R, G, B
        # We want coordinates c0=B, c1=G, c2=R
        c0 = img_scaled[..., 2] # B
        c1 = img_scaled[..., 1] # G
        c2 = img_scaled[..., 0] # R
        
        # Floor indices
        i0 = np.floor(c0).astype(np.int32)
        i1 = np.floor(c1).astype(np.int32)
        i2 = np.floor(c2).astype(np.int32)
        
        # Clamp indices to ensure upper neighbor doesn't overflow
        # Max index is size-1. So i must be <= size-2 to allow i+1 <= size-1
        np.clip(i0, 0, self.lut_size - 2, out=i0)
        np.clip(i1, 0, self.lut_size - 2, out=i1)
        np.clip(i2, 0, self.lut_size - 2, out=i2)
        
        # Weights (distance from floor)
        d0 = c0 - i0
        d1 = c1 - i1
        d2 = c2 - i2
        
        # Expand dims for broadcasting weights against the 3 RGB channels of the value
        # d0 shape (H, W), needs to be (H, W, 1) to multiply with (H, W, 3) result
        wd0 = d0[..., np.newaxis]
        wd1 = d1[..., np.newaxis]
        wd2 = d2[..., np.newaxis]
        
        # 8 Neighbors lookup
        # Table shape: [B, G, R, 3_values]
        # Indices: i0->B, i1->G, i2->R
        
        # c000: i0, i1, i2
        # c001: i0, i1, i2+1
        # ...
        
        # Use advanced indexing
        # For performance on large images, this might use significant RAM.
        # But for 12MP, 8 copies is a bit heavy but usually fine on modern machines (approx 100MB * 8).
        # Optimization: Calculate accumulation directly if RAM is tight, but explicit is clearer.
        
        # Fetch corners
        c000 = self.table[i0,   i1,   i2]
        c001 = self.table[i0,   i1,   i2+1]
        c010 = self.table[i0,   i1+1, i2]
        c011 = self.table[i0,   i1+1, i2+1]
        c100 = self.table[i0+1, i1,   i2]
        c101 = self.table[i0+1, i1,   i2+1]
        c110 = self.table[i0+1, i1+1, i2]
        c111 = self.table[i0+1, i1+1, i2+1]
        
        # Interpolate along last axis (R) -> results depend on i0, i1
        c00 = c000 * (1 - wd2) + c001 * wd2
        c01 = c010 * (1 - wd2) + c011 * wd2
        c10 = c100 * (1 - wd2) + c101 * wd2
        c11 = c110 * (1 - wd2) + c111 * wd2
        
        # Interpolate along middle axis (G) -> results depend on i0
        c0_ = c00 * (1 - wd1) + c01 * wd1
        c1_ = c10 * (1 - wd1) + c11 * wd1
        
        # Interpolate along first axis (B)
        c = c0_ * (1 - wd0) + c1_ * wd0
        
        # Result is now in range 0.0 - 1.0 (usually)
        # Clamp and convert to uint8
        c = np.clip(c, 0.0, 1.0)
        return (c * 255).astype(np.uint8)
