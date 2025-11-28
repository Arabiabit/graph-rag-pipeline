"""
Markdown File Chunker
Scans data folder and creates chunks from .md files
"""
import json
import re
from pathlib import Path
from typing import List, Dict, Set
from tqdm import tqdm

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DATA_SOURCE, CHUNKS_FILE, CHUNK_SIZE, CHUNK_OVERLAP, SAMPLE_SIZE, PROJECT_TYPES, OUTPUT_DIR

# File to track processed files
PROCESSED_FILES_PATH = OUTPUT_DIR / "processed_files.json"


class MarkdownChunker:
    def __init__(self, data_source: Path = None, chunk_size: int = None, overlap: int = None):
        self.data_source = data_source or DATA_SOURCE
        self.chunk_size = chunk_size or CHUNK_SIZE
        self.overlap = overlap or CHUNK_OVERLAP
        self.processed_files = self._load_processed_files()

    def _load_processed_files(self) -> Set[str]:
        """Load the set of already processed file paths"""
        if PROCESSED_FILES_PATH.exists():
            with open(PROCESSED_FILES_PATH, 'r') as f:
                return set(json.load(f))
        return set()

    def _save_processed_files(self):
        """Save the set of processed file paths"""
        with open(PROCESSED_FILES_PATH, 'w') as f:
            json.dump(list(self.processed_files), f, indent=2)
        print(f"   📝 Tracked {len(self.processed_files)} processed files")

    def find_markdown_files(self, sample_mode: bool = False, only_new: bool = True) -> List[Path]:
        """Find all markdown files in the data source directory

        Args:
            sample_mode: If True, limit to SAMPLE_SIZE files
            only_new: If True, only return files not yet processed
        """
        print(f"\n📁 Scanning for markdown files in: {self.data_source}")

        if not self.data_source.exists():
            print(f"❌ Error: Data source not found: {self.data_source}")
            return []

        # Find all .md files
        md_files = list(self.data_source.rglob("*.md"))

        # Filter to page files (exclude full_content.md)
        page_files = [f for f in md_files if "page" in f.name.lower() and "full_content" not in f.name.lower()]

        print(f"   Found {len(md_files)} total .md files")
        print(f"   Found {len(page_files)} page files")
        print(f"   Already processed: {len(self.processed_files)} files")

        # Filter out already processed files
        if only_new and self.processed_files:
            new_files = [f for f in page_files if str(f) not in self.processed_files]
            print(f"   🆕 New files to process: {len(new_files)}")
            page_files = new_files

        if sample_mode and len(page_files) > SAMPLE_SIZE:
            # Get sample from different directories for diversity
            page_files = page_files[:SAMPLE_SIZE]
            print(f"   Sample mode: Using {SAMPLE_SIZE} files")

        return page_files

    def extract_project_info(self, file_path: Path) -> Dict:
        """Extract project information from file path"""
        path_str = str(file_path)

        # Extract project type from path
        project_type = "Unknown"
        for pt in PROJECT_TYPES:
            if pt.lower() in path_str.lower():
                project_type = pt
                break

        # Extract project ID (e.g., GC21_006_SynCon_Litgrid)
        project_id = "Unknown"
        match = re.search(r'(GC\d+_\d+_[^/\\]+)', path_str)
        if match:
            project_id = match.group(1)

        return {
            "project_type": project_type,
            "project_id": project_id,
            "file_path": str(file_path),
            "file_name": file_path.name
        }

    def chunk_text(self, text: str) -> List[str]:
        """Split text into overlapping chunks"""
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        chunks = []
        start = 0
        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk)
            start += self.chunk_size - self.overlap

        return chunks

    def process_file(self, file_path: Path) -> List[Dict]:
        """Process a single markdown file and return chunks"""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            if not content.strip():
                return []

            # Get project info
            project_info = self.extract_project_info(file_path)

            # Create chunks
            text_chunks = self.chunk_text(content)

            chunks = []
            for i, chunk_text in enumerate(text_chunks):
                chunk = {
                    "chunk_id": f"{project_info['project_id']}_{file_path.stem}_chunk_{i}",
                    "text": chunk_text,
                    "project_type": project_info["project_type"],
                    "project_id": project_info["project_id"],
                    "source_file": str(file_path),
                    "chunk_index": i
                }
                chunks.append(chunk)

            return chunks

        except Exception as e:
            print(f"   ⚠️ Error processing {file_path}: {e}")
            return []

    def process_all(self, sample_mode: bool = False, only_new: bool = True) -> List[Dict]:
        """Process all markdown files and return all chunks

        Args:
            sample_mode: If True, limit to SAMPLE_SIZE files
            only_new: If True, only process files not yet processed
        """
        files = self.find_markdown_files(sample_mode=sample_mode, only_new=only_new)

        if not files:
            if only_new:
                print("✅ No new markdown files to process! Database is up to date.")
            else:
                print("❌ No markdown files found!")
            return []

        print(f"\n📝 Processing {len(files)} files...")

        all_chunks = []
        for file_path in tqdm(files, desc="Chunking files"):
            chunks = self.process_file(file_path)
            all_chunks.extend(chunks)
            # Track this file as processed
            self.processed_files.add(str(file_path))

        # Save the updated list of processed files
        self._save_processed_files()

        print(f"\n✅ Created {len(all_chunks)} chunks from {len(files)} files")

        # Statistics
        project_types = {}
        for chunk in all_chunks:
            pt = chunk.get("project_type", "Unknown")
            project_types[pt] = project_types.get(pt, 0) + 1

        print("\n📊 Chunks by project type:")
        for pt, count in sorted(project_types.items()):
            print(f"   {pt}: {count} chunks")

        return all_chunks

    def save_chunks(self, chunks: List[Dict], output_path: Path = None, append: bool = True):
        """Save chunks to JSON file

        Args:
            chunks: List of chunk dictionaries
            output_path: Path to save the chunks
            append: If True, append to existing chunks file
        """
        output_path = output_path or CHUNKS_FILE
        output_path.parent.mkdir(parents=True, exist_ok=True)

        existing_chunks = []
        if append and output_path.exists():
            with open(output_path, 'r', encoding='utf-8') as f:
                existing_chunks = json.load(f)
            print(f"   📂 Existing chunks: {len(existing_chunks)}")

        # Combine existing and new chunks
        all_chunks = existing_chunks + chunks

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(all_chunks, f, indent=2, ensure_ascii=False)

        print(f"\n💾 Saved {len(all_chunks)} total chunks to: {output_path}")
        if append and existing_chunks:
            print(f"   (Added {len(chunks)} new chunks)")

    def load_chunks(self, input_path: Path = None) -> List[Dict]:
        """Load chunks from JSON file"""
        input_path = input_path or CHUNKS_FILE

        if not input_path.exists():
            print(f"❌ Chunks file not found: {input_path}")
            return []

        with open(input_path, 'r', encoding='utf-8') as f:
            chunks = json.load(f)

        print(f"📂 Loaded {len(chunks)} chunks from: {input_path}")
        return chunks


# CLI for standalone testing
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Markdown Chunker")
    parser.add_argument("--sample", action="store_true", help="Use sample mode (10 files)")
    args = parser.parse_args()

    chunker = MarkdownChunker()
    chunks = chunker.process_all(sample_mode=args.sample)

    if chunks:
        chunker.save_chunks(chunks)
