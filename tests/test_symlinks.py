
import os

from rich.text import Text
from rich.tree import Tree

from ttree.cli import build_tree


def _label_text(node: Tree) -> str:
    label = node.label
    if hasattr(label, "plain"):
        return label.plain
    return Text.from_markup(str(label)).plain


def _labels(tree: Tree) -> list[str]:
    labels = []
    for child in tree.children:
        labels.append(_label_text(child))
    return labels


def test_build_tree_shows_symlinks_and_targets(tmp_path) -> None:
    real_file = tmp_path / "real.txt"
    real_file.write_text("content")
    
    link_file = tmp_path / "link.txt"
    os.symlink(real_file, link_file)
    
    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=False,
    )
    
    # We expect the link to be shown with its target
    # The target path in the output will be the absolute path because os.readlink returns what was passed to symlink?
    # Actually os.readlink returns the exact string stored in the link.
    # In this test we passed an absolute path to os.symlink (real_file is absolute).
    # So we expect "link.txt -> /path/to/real.txt"
    
    labels = _labels(tree)
    assert len(labels) == 2
    assert "real.txt" in labels
    
    # Find the link label
    link_label = next(l for l in labels if l.startswith("link.txt"))
    assert f"link.txt -> {real_file}" == link_label


def test_build_tree_follows_directory_symlink(tmp_path) -> None:
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    (real_dir / "inner.txt").write_text("data")

    link_dir = tmp_path / "link"
    os.symlink(real_dir, link_dir)

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=False,
    )

    labels = _labels(tree)
    assert any(label.startswith("link") for label in labels)

    link_branch = next(child for child in tree.children if _label_text(child).startswith("link"))
    assert _label_text(link_branch).startswith(f"link -> {real_dir}")
    assert "inner.txt" in _labels(link_branch)


def test_build_tree_detects_symlink_cycles(tmp_path) -> None:
    """Test that circular symlinks don't cause infinite recursion."""
    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    dir_a.mkdir()
    dir_b.mkdir()

    # Create a cycle: dir_a/link_to_b -> dir_b, dir_b/link_to_a -> dir_a
    link_to_b = dir_a / "link_to_b"
    link_to_a = dir_b / "link_to_a"
    os.symlink(dir_b, link_to_b)
    os.symlink(dir_a, link_to_a)

    # This should not hang or cause infinite recursion
    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=10,
        max_dirs_to_list=10,
        show_all=False,
    )

    # Should show both directories at top level
    labels = _labels(tree)
    assert any("dir_a" in label for label in labels)
    assert any("dir_b" in label for label in labels)

    # Should not recursively follow the cycle infinitely
    # The tree should be finite (verified by function completing)


def test_build_tree_handles_broken_symlinks(tmp_path) -> None:
    """Test that broken symlinks (pointing to non-existent targets) are handled gracefully."""
    # Create a symlink to a non-existent file
    broken_link = tmp_path / "broken_link.txt"
    os.symlink("/nonexistent/path/to/file.txt", broken_link)

    # Create a symlink to a file that will be deleted
    real_file = tmp_path / "temp.txt"
    real_file.write_text("temp")
    dangling_link = tmp_path / "dangling_link.txt"
    os.symlink(real_file, dangling_link)
    real_file.unlink()  # Remove the target

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=10,
        max_dirs_to_list=10,
        show_all=False,
    )

    labels = _labels(tree)
    # Should still show the symlinks, even if broken
    # The exact behavior depends on implementation, but it should not crash
    assert len(labels) == 2
    # Both symlinks should appear with their targets shown
    assert any("broken_link.txt" in label for label in labels)
    assert any("dangling_link.txt" in label for label in labels)


def test_build_tree_handles_symlink_to_parent_directory(tmp_path) -> None:
    """Test that symlink pointing to a parent directory doesn't cause infinite recursion."""
    sub_dir = tmp_path / "subdir"
    sub_dir.mkdir()

    # Create symlink inside subdir that points back to parent
    link_to_parent = sub_dir / "link_to_parent"
    os.symlink(tmp_path, link_to_parent)

    # Add a file so we can verify structure
    (tmp_path / "file.txt").write_text("data")

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=10,
        max_dirs_to_list=10,
        show_all=False,
    )

    # Should complete without infinite recursion
    labels = _labels(tree)
    assert any("file.txt" in label for label in labels)
    assert any("subdir" in label for label in labels)
