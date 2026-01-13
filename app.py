import streamlit as st
import numpy as np
from PIL import Image
import os
from pathlib import Path
import io
import time
from lut_engine import LutEngine

# Try to enable HEIC support
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_SUPPORT = True
except ImportError:
    HEIC_SUPPORT = False

# Configuration
LUT_DIR = Path("lut")
PREVIEW_MAX_SIZE = 1024
ALLOWED_TYPES = ["jpg", "jpeg", "png", "webp"]
if HEIC_SUPPORT:
    ALLOWED_TYPES.extend(["heic", "heif"])

st.set_page_config(
    page_title="Fujifilm camera film style LUT Photo Grader",
    page_icon="🎨",
    layout="wide"
)

def get_lut_files(root_dir):
    """Recursively find all .cube files."""
    lut_files = []
    root = Path(root_dir)
    if not root.exists():
        return []
    
    for path in root.rglob("*.cube"):
        # Store relative path for display, and absolute for loading
        rel_path = path.relative_to(root)
        lut_files.append({
            "display": str(rel_path),
            "path": path
        })
    # Sort by display name
    lut_files.sort(key=lambda x: x["display"])
    return lut_files

@st.cache_resource
def get_engine():
    """Return a persistent engine instance."""
    return LutEngine()

def resize_image(image, max_size):
    """Resize image preserving aspect ratio."""
    w, h = image.size
    if max(w, h) <= max_size:
        return image, 1.0
    
    scale = max_size / max(w, h)
    new_w = int(w * scale)
    new_h = int(h * scale)
    return image.resize((new_w, new_h), Image.Resampling.LANCZOS), scale

def main():
    st.title(" Fujifilm camera film style LUT Photo Grader")
    st.markdown("本地 3D LUT 调色工具 - 安全、私密、高效")

    # Initialize Session State early to avoid AttributeErrors
    if "selected_lut_path" not in st.session_state:
        st.session_state.selected_lut_path = None

    # --- Sidebar: LUT Selection ---
    st.sidebar.header("滤镜设置")
    
    # 1. Scan and Organize LUTs
    all_luts = get_lut_files(LUT_DIR)
    
    if not all_luts:
        st.sidebar.error(f"在 `{LUT_DIR}` 目录下未找到 .cube 文件。")
        st.stop()

    # Group logic for Level 1 and Level 2
    # We need to maintain state for L1 and L2 selection to support reverse sync
    
    # Analyze all paths to find the correct L1/L2 for the currently selected LUT (Sync Logic)
    current_l1_index = 0
    current_l2_index = 0
    
    # Default selection state if not set
    if "selected_l1" not in st.session_state:
        st.session_state.selected_l1 = None
    if "selected_l2" not in st.session_state:
        st.session_state.selected_l2 = None

    # If we have a selected LUT path, reverse engineer its L1/L2 location
    if st.session_state.selected_lut_path:
        try:
            # Find the entry
            target = next((x for x in all_luts if x["path"] == st.session_state.selected_lut_path), None)
            if target:
                p = Path(target["display"])
                # L1 is the first part
                # If file is in root (lut/file.cube), parent is "."
                if len(p.parts) > 1:
                    target_l1 = p.parts[0]
                    # L2 is the parent relative to L1
                    target_l2 = str(p.parent.relative_to(target_l1))
                else:
                    target_l1 = "(根目录)"
                    target_l2 = "(无)"
                
                st.session_state.selected_l1 = target_l1
                st.session_state.selected_l2 = target_l2
        except Exception:
            pass

    # --- Level 1 Selection ---
    # Extract unique L1 folders
    l1_set = set()
    for entry in all_luts:
        p = Path(entry["display"])
        if len(p.parts) > 1:
            l1_set.add(p.parts[0])
        else:
            l1_set.add("(根目录)")
    
    l1_options = sorted(list(l1_set))
    
    # Calculate index for L1 box
    if st.session_state.selected_l1 in l1_options:
        current_l1_index = l1_options.index(st.session_state.selected_l1)
        
    selected_l1 = st.sidebar.selectbox("📂 一级目录", l1_options, index=current_l1_index, key="sb_l1")

    # --- Level 2 Selection ---
    # Filter files belonging to selected L1
    luts_in_l1 = []
    for entry in all_luts:
        p = Path(entry["display"])
        is_root = len(p.parts) == 1
        
        if selected_l1 == "(根目录)":
            if is_root:
                luts_in_l1.append(entry)
        else:
            if not is_root and p.parts[0] == selected_l1:
                luts_in_l1.append(entry)

    # Extract unique L2 folders from this subset
    l2_set = set()
    for entry in luts_in_l1:
        p = Path(entry["display"])
        if selected_l1 == "(根目录)":
            l2_set.add("(无)")
        else:
            # relative path from L1
            # e.g. Sony/SLog3/file.cube -> SLog3
            # e.g. Sony/file.cube -> .
            rel_parent = p.parent.relative_to(selected_l1)
            l2_name = str(rel_parent)
            if l2_name == ".":
                l2_name = "(当前文件夹)"
            l2_set.add(l2_name)
            
    l2_options = sorted(list(l2_set))
    
    # Calculate index for L2 box
    # If the previously selected L2 is not in the new options (folder switched), default to 0
    if st.session_state.selected_l2 in l2_options:
        current_l2_index = l2_options.index(st.session_state.selected_l2)
    else:
        current_l2_index = 0
        
    selected_l2 = st.sidebar.selectbox("📂 二级目录", l2_options, index=current_l2_index, key="sb_l2")

    # --- Final LUT Selection ---
    # Filter files by L1 + L2
    folder_luts = []
    for entry in luts_in_l1:
        p = Path(entry["display"])
        if selected_l1 == "(根目录)":
            folder_luts.append(entry)
        else:
            rel_parent = p.parent.relative_to(selected_l1)
            l2_name = str(rel_parent)
            if l2_name == ".": 
                l2_name = "(当前文件夹)"
            
            if l2_name == selected_l2:
                folder_luts.append(entry)
    
    # Helper to find index of currently selected path in the new folder list
    current_index = 0
    if st.session_state.selected_lut_path:
        for i, entry in enumerate(folder_luts):
            if entry["path"] == st.session_state.selected_lut_path:
                current_index = i
                break
    
    # Callback to handle manual selection from the dropdown
    def update_selection_from_box():
        selection = st.session_state.lut_selectbox
        if selection:
            st.session_state.selected_lut_path = selection["path"]

    # Ensure lut_selectbox state is initialized
    if "lut_selectbox" not in st.session_state or (folder_luts and st.session_state.lut_selectbox["path"] != folder_luts[current_index]["path"]):
         if folder_luts:
             st.session_state.lut_selectbox = folder_luts[current_index]

    if not folder_luts:
        st.sidebar.warning("该目录下没有 LUT 文件")
        selected_lut_entry = None
    else:
        selected_lut_entry = st.sidebar.selectbox(
            "✨ 选择滤镜 (LUT)",
            folder_luts,
            format_func=lambda x: Path(x["display"]).name,
            key="lut_selectbox",
            on_change=update_selection_from_box
        )

    
    # Load LUT
    engine = get_engine()
    lut_loaded = False
    error_msg = None

    if st.session_state.selected_lut_path:
        try:
            engine.load_cube(st.session_state.selected_lut_path)
            lut_loaded = True
            with st.sidebar.expander("📝 滤镜详情"):
                st.markdown(f"**名称:** {engine.name}")
                st.markdown(f"**尺寸:** {engine.lut_size}^3")
                st.text(f"范围 Min: {engine.domain_min}")
                st.text(f"范围 Max: {engine.domain_max}")
        except Exception as e:
            error_msg = str(e)
            st.sidebar.error(f"加载失败: {e}")

    # --- Main Area: Image Upload ---
    if not HEIC_SUPPORT:
        st.sidebar.info("💡 如需支持 HEIC 格式，请运行: `pip install pillow-heif`。")

    uploaded_file = st.file_uploader("📤 上传照片", type=ALLOWED_TYPES)

    if uploaded_file:
        try:
            original_image = Image.open(uploaded_file).convert("RGB")
            
            # --- Sidebar Gallery ---
            st.sidebar.markdown("---")
            st.sidebar.subheader(f"🖼️ 快速预览")
            st.sidebar.caption(f"{selected_l1} / {selected_l2}")
            
            if "gallery_cache" not in st.session_state:
                st.session_state.gallery_cache = {"key": None, "images": []}

            # Update cache key to include L1 and L2
            current_cache_key = f"{uploaded_file.name}_{selected_l1}_{selected_l2}"
            
            if st.session_state.gallery_cache["key"] == current_cache_key:
                gallery_items = st.session_state.gallery_cache["images"]
            else:
                gallery_thumb, _ = resize_image(original_image, 150)
                gallery_thumb_arr = np.array(gallery_thumb)
                temp_items = []
                # Use the filtered folder_luts from above
                process_list = folder_luts[:20]
                temp_engine = LutEngine()
                for entry in process_list:
                    try:
                        temp_engine.load_cube(entry["path"])
                        preview_arr = temp_engine.apply(gallery_thumb_arr)
                        temp_items.append({"path": entry["path"], "img": preview_arr, "name": Path(entry["display"]).name})
                    except Exception: pass
                st.session_state.gallery_cache["key"] = current_cache_key
                st.session_state.gallery_cache["images"] = temp_items
                gallery_items = temp_items

            gal_cols = st.sidebar.columns(2)
            for i, item in enumerate(gallery_items):
                col = gal_cols[i % 2]
                with col:
                    st.image(item["img"], use_container_width=True, clamp=True)
                    if st.button(f"预览##{i}", key=f"btn_{item['path']}", use_container_width=True):
                        # 1. Update Path
                        st.session_state.selected_lut_path = item["path"]
                        # 2. Rerun to let the top logic sync the selectbox
                        st.rerun()
                    st.caption(item["name"])
            
            if len(folder_luts) > 20:
                st.sidebar.caption(" (仅显示前 20 个...)")

            # --- Main Preview ---
            if lut_loaded:
                preview_img, scale = resize_image(original_image, PREVIEW_MAX_SIZE)
                preview_array = np.array(preview_img)
                
                st.subheader("效果对比")
                col1, col2 = st.columns(2)
                with col1:
                    st.image(preview_img, caption="原图", use_container_width=True)
                
                start_time = time.time()
                processed_array = engine.apply(preview_array)
                proc_time = time.time() - start_time
                processed_img = Image.fromarray(processed_array)
                
                with col2:
                    st.image(processed_img, caption=f"效果图 ({proc_time:.3f}秒)", use_container_width=True)

                # --- Export ---
                st.markdown("---")
                st.subheader("💾 导出")
                with st.expander("导出设置", expanded=True):
                    fmt = st.selectbox("格式", ["JPG", "PNG"])
                    quality = st.slider("质量", 1, 100, 95) if fmt == "JPG" else 100
                    
                    if st.button("🚀 处理高清原图并下载", use_container_width=True):
                        with st.spinner("正在处理..."):
                            full_processed = engine.apply(np.array(original_image))
                            full_img = Image.fromarray(full_processed)
                            buf = io.BytesIO()
                            ext = ".jpg" if fmt == "JPG" else ".png"
                            full_img.save(buf, format="JPEG" if fmt == "JPG" else "PNG", quality=quality)
                            
                            safe_name = "".join([c for c in engine.name if c.isalnum() or c in (' ','-','_')]).strip()
                            st.download_button(
                                label=f"下载 {Path(uploaded_file.name).stem}_{safe_name}{ext}",
                                data=buf.getvalue(),
                                file_name=f"{Path(uploaded_file.name).stem}_{safe_name}{ext}",
                                mime="image/jpeg" if fmt == "JPG" else "image/png"
                            )

        except Exception as e:
            st.error(f"处理出错: {e}")
            import traceback
            traceback.print_exc()

    elif uploaded_file and error_msg:
        st.error(f"由于滤镜加载失败，无法处理: {error_msg}")

    # --- Footer ---
    st.markdown("---")
    st.markdown(
        '<div style="text-align: center; color: #888;">'
        '本站 LUT 文件来源：<a href="https://space.bilibili.com/17466521" target="_blank" style="color: #ff6699; text-decoration: none;">风羽酱-sdk</a>'
        '</div>',
        unsafe_allow_html=True
    )

if __name__ == "__main__":
    main()
