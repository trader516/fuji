# LUT Photo Grader

A local WebUI tool for applying 3D LUTs (.cube) to photos. 
Built with Python, Streamlit, and Numpy.

## Features

- **Recursive Scanning**: Automatically finds `.cube` files in the `lut/` directory and subdirectories.
- **Fast Preview**: Resizes images for quick real-time preview.
- **High Quality Export**: Applies LUT to the full-resolution original image for export.
- **Secure & Offline**: Runs locally on your machine. No data is sent to the cloud.

## Setup

### Prerequisites

- Python 3.8+
- macOS/Linux/Windows

### Installation

1.  **Create a Virtual Environment** (Recommended):
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```

2.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

3.  **Add LUTs**:
    Place your `.cube` files inside the `lut/` folder. You can create subfolders to organize them.
    
    Example structure:
    ```
    lut/
    ├── Cinematic/
    │   ├── teal_orange.cube
    │   └── vintage.cube
    ├── Standard/
    │   └── log_to_rec709.cube
    ```

## Usage

1.  **Run the App**:
    ```bash
    streamlit run app.py
    ```

2.  **Open Browser**:
    The app usually opens automatically at `http://localhost:8501`.

3.  **Workflow**:
    - Select a LUT from the sidebar.
    - Upload an image (JPG, PNG, WEBP).
    - Compare the Before/After preview.
    - Adjust export settings (JPG Quality) if needed.
    - Click "Process Full Resolution & Download".

## Troubleshooting

- **Error: "No module named ..."**: Ensure you activated the virtual environment before running the app.
- **LUT not showing**: Make sure the file extension is exactly `.cube` and it is inside the `lut` folder.
- **Slow Preview**: Very large LUTs (e.g. 65^3) might take a moment to calculate even with numpy optimization.

## License

MIT License.
