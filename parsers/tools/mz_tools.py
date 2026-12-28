from parsers.tools.parse_tools import *
from constants import FS_IMAGE_MAP, IS_IMAGE_MAP, MIZUUMI_HEADER_MAP

MIZUUMI_IMAGE_MAP = {}
for raw_map in (FS_IMAGE_MAP, IS_IMAGE_MAP):
    for path, token in raw_map.items():
        MIZUUMI_IMAGE_MAP[path] = token
        clean_name = re.sub(r"^\d+px-", "", path.split("/")[-1])
        MIZUUMI_IMAGE_MAP[clean_name] = token

def extract_mz_text(tag: Tag) -> str:
    return extract_text_with_inputs(tag, image_src_map=MIZUUMI_IMAGE_MAP)