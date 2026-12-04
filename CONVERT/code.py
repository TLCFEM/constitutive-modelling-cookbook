import sys
from os import walk
from os.path import dirname, join
from re import compile as re_compile
from re import escape as re_escape
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve
from zipfile import ZipFile

all_files = {}
all_headers = {}


def index_project(
    source: str | None = None,
):
    if source is None:
        source = "https://github.com/TLCFEM/suanPan/archive/refs/heads/dev.zip"

    with TemporaryDirectory() as tmp_dir:
        if source.startswith("http"):
            file_path = join(tmp_dir, "dev.zip")
            urlretrieve(source, file_path)

            archive_path = join(tmp_dir, "suanPan")

            with ZipFile(file_path, "r") as zip_archive:
                zip_archive.extractall(archive_path)
        else:
            archive_path = source

        cpp_files = {}
        header_files = {}
        for root, _, files in walk(archive_path):
            for file in files:
                source_file = join(root, file)
                if "Include" in source_file:
                    continue
                if file.endswith(".cpp"):
                    with open(source_file, "r") as f:
                        cpp_files[file.replace(".cpp", "")] = f.read().split("\n")
                elif file.endswith(".h"):
                    with open(source_file, "r") as f:
                        header_files[file.replace(".h", "")] = f.read().split("\n")

        return cpp_files, header_files


def extract_function_block(lines: list[str], name: str, header: bool) -> list[str]:
    matcher = re_compile(rf"\b{re_escape(name)}\s*\(") if header else None

    for index, line in enumerate(lines):
        if line.lstrip().startswith("//"):
            continue
        if matcher is not None:
            if matcher.search(line) is None:
                continue
        elif name not in line:
            continue

        block = []
        depth = 0
        opened = False
        for body_line in lines[index:]:
            block.append(body_line)
            depth += body_line.count("{") - body_line.count("}")
            opened = opened or "{" in body_line
            if opened and depth <= 0:
                return block
            if not opened and body_line.rstrip().endswith(";"):
                break

    return []


def extract_function(token: str):
    class_name, function_name = token.split("::", 1)
    if "::" not in function_name:
        function_name = token

    # implementation files take precedence
    if class_name in all_files and (
        block := extract_function_block(
            all_files[class_name], function_name, header=False
        )
    ):
        return block

    # fall back to the header for inline/template implementations
    if class_name in all_headers:
        for name in dict.fromkeys((function_name.split("::")[-1], function_name)):
            if block := extract_function_block(
                all_headers[class_name], name, header=True
            ):
                return block

    if class_name not in all_files and class_name not in all_headers:
        raise ValueError(f"Class {class_name} not found.")
    raise ValueError(f"Function {token} not found.")


def walk_tex(source: str):
    for root, _, files in walk(source):
        for file in files:
            if not file.endswith(".tex"):
                continue

            tex_file = join(root, file)
            with open(tex_file, "r") as f:
                tex_content = f.read().split("\n")

            all_code_blocks = []
            for i, line in enumerate(tex_content):
                if (
                    r"\begin{cppcode}" == line
                    and "::" in tex_content[i + 1]
                    and not any(c in tex_content[i + 1] for c in "{};")
                    and r"\end{cppcode}" == tex_content[i + 2]
                ):
                    all_code_blocks.append(i + 1)

            if not all_code_blocks:
                continue

            # replace all lines within the text context by the code block extracted
            new_content = []
            for i, line in enumerate(tex_content):
                if i in all_code_blocks:
                    new_content.extend(extract_function(line.strip()))
                else:
                    new_content.append(line)

            with open(tex_file, "w") as f:
                f.write("\n".join(new_content))


if __name__ == "__main__":
    all_files, all_headers = index_project(sys.argv[1] if len(sys.argv) > 1 else None)
    walk_tex(join(dirname(__file__), "../CHAPTER"))
