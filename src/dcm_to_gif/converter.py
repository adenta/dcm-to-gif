#!/usr/bin/env python3
"""
DICOM to WebM Converter
Converts DICOM series to WebM videos with multi-planar views (axial, sagittal, coronal)
"""

import argparse
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Tuple, Optional

import cv2
import numpy as np
import pydicom
from PIL import Image, ImageDraw, ImageFont


class DICOMConverter:
    def __init__(self, dicom_folder: Path, frame_delay: int = 200):
        """
        Initialize DICOM converter.
        
        Args:
            dicom_folder: Path to folder containing DICOM files
            frame_delay: Delay between frames in milliseconds (default: 200ms)
        """
        self.dicom_folder = dicom_folder
        self.frame_delay = frame_delay
        self.fps = 1000 / frame_delay  # Convert ms to fps
        self.window_center = None
        self.window_width = None
        self.dicom_files = []
        self.volume = None
        
    def load_xml_metadata(self) -> None:
        """Load window/level settings from XML file."""
        xml_path = self.dicom_folder / "Analyses"
        if not xml_path.exists():
            print("Warning: No Analyses folder found, using default windowing")
            return
            
        xml_files = list(xml_path.glob("*.xml"))
        if not xml_files:
            print("Warning: No XML file found, using default windowing")
            return
            
        try:
            tree = ET.parse(xml_files[0])
            root = tree.getroot()
            
            # Find Lut2D element with window level/width
            lut2d = root.find(".//Lut2D")
            if lut2d is not None:
                self.window_center = float(lut2d.get("windowlevel", 0))
                self.window_width = float(lut2d.get("windowwidth", 0))
                print(f"Loaded windowing from XML: Center={self.window_center}, Width={self.window_width}")
        except Exception as e:
            print(f"Warning: Could not parse XML file: {e}")
    
    def load_dicom_files(self) -> None:
        """Load and sort all DICOM files."""
        dcm_files = list(self.dicom_folder.glob("*.dcm"))
        if not dcm_files:
            raise ValueError(f"No DICOM files found in {self.dicom_folder}")
        
        print(f"Found {len(dcm_files)} DICOM files")
        
        # Load DICOM files with metadata
        dicom_data = []
        for dcm_file in dcm_files:
            try:
                ds = pydicom.dcmread(dcm_file)
                # Get slice location or instance number for sorting
                slice_loc = getattr(ds, 'SliceLocation', None)
                instance_num = getattr(ds, 'InstanceNumber', None)
                
                # Use slice location if available, otherwise instance number
                sort_key = slice_loc if slice_loc is not None else instance_num
                if sort_key is None:
                    sort_key = 0
                    
                dicom_data.append((sort_key, ds, dcm_file))
            except Exception as e:
                print(f"Warning: Could not read {dcm_file}: {e}")
        
        # Sort by slice location or instance number
        dicom_data.sort(key=lambda x: x[0])
        self.dicom_files = [(ds, path) for _, ds, path in dicom_data]
        
        print(f"Loaded and sorted {len(self.dicom_files)} DICOM files")
        
        # Set default windowing if not loaded from XML
        if self.window_center is None or self.window_width is None:
            first_ds = self.dicom_files[0][0]
            self.window_center = getattr(first_ds, 'WindowCenter', 40)
            self.window_width = getattr(first_ds, 'WindowWidth', 400)
            if isinstance(self.window_center, (list, tuple)):
                self.window_center = self.window_center[0]
            if isinstance(self.window_width, (list, tuple)):
                self.window_width = self.window_width[0]
            print(f"Using DICOM windowing: Center={self.window_center}, Width={self.window_width}")
    
    def build_volume(self) -> None:
        """Build 3D volume from DICOM slices."""
        if not self.dicom_files:
            raise ValueError("No DICOM files loaded")
        
        # Get dimensions from first slice
        first_ds = self.dicom_files[0][0]
        rows = first_ds.Rows
        cols = first_ds.Columns
        num_slices = len(self.dicom_files)
        
        print(f"Building volume: {rows}x{cols}x{num_slices}")
        
        # Initialize volume
        self.volume = np.zeros((num_slices, rows, cols), dtype=np.float32)
        
        # Load pixel data
        for i, (ds, _) in enumerate(self.dicom_files):
            pixel_array = ds.pixel_array.astype(np.float32)
            
            # Apply rescale slope and intercept if present
            slope = getattr(ds, 'RescaleSlope', 1)
            intercept = getattr(ds, 'RescaleIntercept', 0)
            pixel_array = pixel_array * slope + intercept
            
            self.volume[i] = pixel_array
        
        print(f"Volume built successfully: shape={self.volume.shape}")
    
    def apply_windowing(self, pixel_array: np.ndarray) -> np.ndarray:
        """
        Apply window/level to pixel data and convert to 8-bit.
        
        Args:
            pixel_array: Input pixel array
            
        Returns:
            8-bit grayscale image
        """
        # Calculate window bounds
        window_min = self.window_center - self.window_width / 2
        window_max = self.window_center + self.window_width / 2
        
        # Apply windowing
        windowed = np.clip(pixel_array, window_min, window_max)
        
        # Normalize to 0-255
        windowed = ((windowed - window_min) / (window_max - window_min) * 255).astype(np.uint8)
        
        # Flip vertically to correct orientation
        windowed = np.flipud(windowed)
        
        return windowed
    
    def add_metadata_overlay(self, image: np.ndarray, slice_num: int, total_slices: int, 
                            orientation: str) -> np.ndarray:
        """
        Add metadata overlay to image.
        
        Args:
            image: Input image (grayscale)
            slice_num: Current slice number
            total_slices: Total number of slices
            orientation: View orientation (axial, sagittal, coronal)
            
        Returns:
            Image with metadata overlay
        """
        # Convert to RGB for text rendering (PIL doesn't support alpha on grayscale)
        pil_image = Image.fromarray(image).convert('RGB')
        draw = ImageDraw.Draw(pil_image)
        
        # Try to use a better font, fall back to default if not available
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
        except:
            font = ImageFont.load_default()
        
        # Prepare metadata text
        metadata_lines = [
            f"Orientation: {orientation.upper()}",
            f"Slice: {slice_num + 1}/{total_slices}",
            f"Window: C={self.window_center:.1f} W={self.window_width:.1f}",
        ]
        
        # Add patient info if available
        if self.dicom_files:
            ds = self.dicom_files[0][0]
            patient_id = getattr(ds, 'PatientID', 'Unknown')
            study_date = getattr(ds, 'StudyDate', 'Unknown')
            metadata_lines.insert(0, f"Patient: {patient_id}")
            metadata_lines.insert(1, f"Date: {study_date}")
        
        # Draw text with background
        y_offset = 10
        for line in metadata_lines:
            # Get text bounding box
            bbox = draw.textbbox((10, y_offset), line, font=font)
            
            # Draw semi-transparent background (black)
            draw.rectangle(
                [(bbox[0] - 5, bbox[1] - 2), (bbox[2] + 5, bbox[3] + 2)],
                fill=(0, 0, 0)
            )
            
            # Draw text (white)
            draw.text((10, y_offset), line, fill=(255, 255, 255), font=font)
            y_offset += bbox[3] - bbox[1] + 5
        
        return np.array(pil_image)
    
    def create_video(self, frames: List[np.ndarray], output_path: Path, 
                    orientation: str) -> None:
        """
        Create WebM video from frames.
        
        Args:
            frames: List of frames (numpy arrays)
            output_path: Output video path
            orientation: View orientation
        """
        if not frames:
            raise ValueError("No frames to create video")
        
        height, width = frames[0].shape
        
        # Create video writer (use MP4V codec which is more compatible)
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        output_path_mp4 = output_path.with_suffix('.mp4')
        out = cv2.VideoWriter(
            str(output_path_mp4),
            fourcc,
            self.fps,
            (width, height),
            isColor=True
        )
        
        if not out.isOpened():
            raise RuntimeError(f"Could not create video writer for {output_path_mp4}")
        
        print(f"Creating {orientation} video: {len(frames)} frames at {self.fps:.2f} fps")
        
        # Write frames with metadata overlay
        for i, frame in enumerate(frames):
            frame_with_overlay = self.add_metadata_overlay(
                frame, i, len(frames), orientation
            )
            # Convert RGB to BGR for OpenCV
            frame_bgr = cv2.cvtColor(frame_with_overlay, cv2.COLOR_RGB2BGR)
            out.write(frame_bgr)
        
        out.release()
        print(f"Created {output_path_mp4}")
    
    def generate_axial_video(self, output_path: Path) -> None:
        """Generate axial view video (slices through Z axis)."""
        frames = []
        for i in range(self.volume.shape[0]):
            slice_data = self.volume[i, :, :]
            windowed = self.apply_windowing(slice_data)
            frames.append(windowed)
        
        self.create_video(frames, output_path, "axial")
    
    def generate_sagittal_video(self, output_path: Path) -> None:
        """Generate sagittal view video (slices through X axis)."""
        frames = []
        for i in range(self.volume.shape[2]):
            slice_data = self.volume[:, :, i]
            windowed = self.apply_windowing(slice_data)
            frames.append(windowed)
        
        self.create_video(frames, output_path, "sagittal")
    
    def generate_coronal_video(self, output_path: Path) -> None:
        """Generate coronal view video (slices through Y axis)."""
        frames = []
        for i in range(self.volume.shape[1]):
            slice_data = self.volume[:, i, :]
            windowed = self.apply_windowing(slice_data)
            frames.append(windowed)
        
        self.create_video(frames, output_path, "coronal")
    
    def convert(self, output_dir: Path) -> None:
        """
        Convert DICOM series to WebM videos.
        
        Args:
            output_dir: Output directory for videos
        """
        # Load metadata and DICOM files
        self.load_xml_metadata()
        self.load_dicom_files()
        self.build_volume()
        
        # Create output directory
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Get folder name for output file prefix
        folder_name = self.dicom_folder.name
        
        # Generate all three views
        print("\nGenerating videos...")
        self.generate_axial_video(output_dir / f"{folder_name}_axial.webm")
        self.generate_sagittal_video(output_dir / f"{folder_name}_sagittal.webm")
        self.generate_coronal_video(output_dir / f"{folder_name}_coronal.webm")
        
        print("\nConversion complete!")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Convert DICOM series to WebM videos with multi-planar views"
    )
    parser.add_argument(
        "dicom_folder",
        type=str,
        help="Path to folder containing DICOM files"
    )
    parser.add_argument(
        "--frame-delay",
        type=int,
        default=200,
        help="Delay between frames in milliseconds (default: 200ms)"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="output",
        help="Output directory for videos (default: output)"
    )
    
    args = parser.parse_args()
    
    # Validate input
    dicom_folder = Path(args.dicom_folder)
    if not dicom_folder.exists():
        print(f"Error: Folder not found: {dicom_folder}")
        sys.exit(1)
    
    if not dicom_folder.is_dir():
        print(f"Error: Not a directory: {dicom_folder}")
        sys.exit(1)
    
    # Convert
    try:
        converter = DICOMConverter(dicom_folder, args.frame_delay)
        converter.convert(Path(args.output_dir))
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
