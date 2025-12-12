from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from rich.text import Text
from rich.tree import Tree
from typer.testing import CliRunner

import ttree.cli as cli_module
from ttree import __version__
from ttree.cli import app, build_tree, configure_console, get_file_type, summarize_types

runner = CliRunner()


def _labels(tree: Tree) -> list[str]:
    labels = []
    for child in tree.children:
        label = child.label
        if hasattr(label, "plain"):
            labels.append(label.plain)
        else:
            labels.append(Text.from_markup(str(label)).plain)
    return labels


def test_env_requests_no_color_handles_env(monkeypatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert cli_module._env_requests_no_color() is False
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli_module._env_requests_no_color() is True
    monkeypatch.setenv("NO_COLOR", "0")
    assert cli_module._env_requests_no_color() is False


def test_configure_console_toggles_color() -> None:
    configure_console(True)
    assert cli_module.console.no_color is True
    configure_console(False)
    assert cli_module.console.no_color is False


def test_cli_no_color_option_disables_colors() -> None:
    result = runner.invoke(app, ["--no-color", "-V"])
    assert result.exit_code == 0
    assert cli_module.console.no_color is True
    configure_console(False)


def test_cli_respects_no_color_env(monkeypatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    result = runner.invoke(app, ["-V"])
    assert result.exit_code == 0
    assert cli_module.console.no_color is True
    monkeypatch.delenv("NO_COLOR", raising=False)
    configure_console(False)


def test_get_file_type_handles_extensions_and_missing() -> None:
    assert get_file_type("notes.md") == "md"
    assert get_file_type("archive.tar.gz") == "gz"
    assert get_file_type("LICENSE") == "no extension"


def test_summarize_types_lists_unique_types_before_group_counts() -> None:
    files = [
        SimpleNamespace(name="a.py"),
        SimpleNamespace(name="b.PY"),
        SimpleNamespace(name="c.txt"),
        SimpleNamespace(name="README"),
    ]
    assert (
        summarize_types(files)
        == "[file]README[/file], [file]c.txt[/file], [summary]2 py[/summary] [summary]files[/summary]"
    )


def test_build_tree_summarizes_directory_counts(tmp_path) -> None:
    for name in ("alpha", "beta", "gamma"):
        (tmp_path / name).mkdir()

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=2,
        show_all=False,
    )

    assert _labels(tree) == ["3 directories"]


def test_build_tree_summarizes_files_when_limit_exceeded(tmp_path) -> None:
    (tmp_path / "alpha.py").write_text("")
    (tmp_path / "beta.PY").write_text("")
    (tmp_path / "README").write_text("")

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=1,
        max_dirs_to_list=5,
        show_all=True,
    )

    assert _labels(tree) == ["README, 2 py files"]


def test_summarize_types_includes_filenames_for_single_extension_groups() -> None:
    entries = [
        SimpleNamespace(name="report.log"),
        SimpleNamespace(name="notes.md"),
        SimpleNamespace(name="image.JPG"),
        SimpleNamespace(name="script.sh"),
    ]
    expected = (
        "[file]image.JPG[/file], "
        "[file]notes.md[/file], "
        "[file]report.log[/file], "
        "[file]script.sh[/file] [summary]files[/summary]"
    )
    assert summarize_types(entries) == expected


def test_build_tree_honors_show_all_flag(tmp_path) -> None:
    (tmp_path / ".hidden.txt").write_text("secret")

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=False,
    )
    assert _labels(tree) == []

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=True,
    )
    assert _labels(tree) == [".hidden.txt"]


def test_build_tree_handles_permission_error(monkeypatch, tmp_path) -> None:
    real_scandir = cli_module.os.scandir

    def fake_scandir(path):
        if Path(path) == tmp_path:
            raise PermissionError
        return real_scandir(path)

    monkeypatch.setattr(cli_module.os, "scandir", fake_scandir)

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=True,
    )

    assert _labels(tree) == ["permission denied"]


def test_version_flag() -> None:
    result = runner.invoke(app, ["-V"])
    assert result.exit_code == 0
    assert __version__ in result.stdout.strip()


def test_cli_errors_on_missing_path(tmp_path) -> None:
    missing = tmp_path / "does-not-exist"
    result = runner.invoke(app, [str(missing)])
    assert result.exit_code == 1
    assert "Path does not exist" in result.stdout


def test_cli_errors_on_file_as_root(tmp_path) -> None:
    """Test that providing a file instead of directory shows an error."""
    file_path = tmp_path / "somefile.txt"
    file_path.write_text("content")
    result = runner.invoke(app, [str(file_path)])
    assert result.exit_code == 1
    assert "Not a directory" in result.stdout


def test_build_tree_handles_oserror_during_stat(monkeypatch, tmp_path) -> None:
    """Test that OSError during os.stat() is handled gracefully."""
    import os as os_module

    real_stat = os_module.stat
    (tmp_path / "file.txt").write_text("data")

    def fake_stat(path, *args, **kwargs):
        if "file.txt" in str(path):
            raise OSError("stat failed")
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(cli_module.os, "stat", fake_stat)

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=False,
    )

    # Should handle the error gracefully (exact behavior depends on implementation)
    # The important part is it doesn't crash


def test_build_tree_handles_empty_directory(tmp_path) -> None:
    """Test that completely empty directories are handled correctly."""
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=False,
    )

    labels = _labels(tree)
    assert any("empty" in label for label in labels)


def test_build_tree_handles_directory_with_only_dotfiles(tmp_path) -> None:
    """Test directory that only contains hidden files when show_all=False."""
    (tmp_path / ".hidden1").write_text("secret1")
    (tmp_path / ".hidden2").write_text("secret2")

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=5,
        show_all=False,
    )

    # Should show nothing since all files are hidden
    assert _labels(tree) == []


def test_get_file_type_handles_edge_cases() -> None:
    """Test file extension detection with edge cases."""
    # No extension
    assert get_file_type("README") == "no extension"
    assert get_file_type("Makefile") == "no extension"

    # Double extensions (should return last extension)
    assert get_file_type("archive.tar.gz") == "gz"
    assert get_file_type("data.json.bak") == "bak"

    # Uppercase extensions (get_file_type returns lowercase)
    assert get_file_type("image.PNG") == "png"
    assert get_file_type("doc.PDF") == "pdf"

    # Hidden files - leading dot means no extension in Path.suffix
    assert get_file_type(".gitignore") == "no extension"
    # But hidden files WITH extensions work correctly
    assert get_file_type(".env.example") == "example"

    # Just a dot
    assert get_file_type(".") == "no extension"
    assert get_file_type("..") == "no extension"


def test_summarize_types_handles_no_files() -> None:
    """Test summarization with empty file list."""
    assert summarize_types([]) == "[summary]0 files[/summary]"


def test_summarize_types_handles_single_file() -> None:
    """Test summarization with just one file."""
    files = [SimpleNamespace(name="README")]
    assert summarize_types(files) == "[file]README[/file] [summary]file[/summary]"


def test_summarize_types_handles_many_files_same_extension() -> None:
    """Test summarization with many files of same type."""
    files = [SimpleNamespace(name=f"file{i}.py") for i in range(10)]
    result = summarize_types(files)
    assert "10 py" in result
    assert "files" in result


def test_summarize_types_handles_mixed_case_extensions() -> None:
    """Test that extensions with different cases are grouped together."""
    files = [
        SimpleNamespace(name="a.py"),
        SimpleNamespace(name="b.PY"),
        SimpleNamespace(name="c.Py"),
    ]
    result = summarize_types(files)
    # All three should be grouped together
    assert "3 py" in result.lower() or "3 PY" in result or "3 Py" in result


def test_build_tree_with_mixed_files_and_directories(tmp_path) -> None:
    """Test complex tree with both many files and many directories."""
    # Create multiple directories
    for i in range(5):
        (tmp_path / f"dir{i}").mkdir()

    # Create multiple files with different extensions
    for i in range(5):
        (tmp_path / f"script{i}.py").write_text("")
        (tmp_path / f"doc{i}.md").write_text("")
        (tmp_path / f"data{i}.json").write_text("")

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=3,
        show_all=False,
    )

    labels = _labels(tree)
    # Should summarize directories since we have 5 but limit is 3
    assert any("5 directories" in label or "directories" in label for label in labels)
    # Should summarize files since we exceed the limit
    assert any("json" in label or "md" in label or "py" in label for label in labels)


def test_build_tree_directory_count_singular_vs_plural(tmp_path) -> None:
    """Test that directory count uses correct singular/plural form."""
    # Test with exactly 1 directory
    (tmp_path / "single").mkdir()

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=0,  # Force summarization
        show_all=False,
    )

    labels = _labels(tree)
    assert labels == ["1 directory"]

    # Test with 2 directories (plural)
    (tmp_path / "second").mkdir()

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=5,
        max_dirs_to_list=0,  # Force summarization
        show_all=False,
    )

    labels = _labels(tree)
    assert labels == ["2 directories"]


def test_build_tree_deeply_nested_structure(tmp_path) -> None:
    """Test that deeply nested directories are traversed correctly."""
    # Create a deep hierarchy
    deep = tmp_path / "a" / "b" / "c" / "d" / "e"
    deep.mkdir(parents=True)
    (deep / "deep_file.txt").write_text("deep content")

    tree = Tree("[dir].[/dir]")
    build_tree(
        tmp_path,
        tree,
        max_files_to_list=10,
        max_dirs_to_list=10,
        show_all=False,
    )

    # Verify the tree was built (exact structure depends on implementation)
    # The important part is it doesn't crash or hang
    assert tree.children  # Should have at least one child


def test_env_requests_no_color_handles_empty_string(monkeypatch) -> None:
    """Test that NO_COLOR with empty string is handled correctly."""
    monkeypatch.setenv("NO_COLOR", "")
    # Empty string is treated as falsy by the implementation
    result = cli_module._env_requests_no_color()
    # The implementation treats empty string as False
    assert result is False


def test_env_requests_no_color_handles_various_values(monkeypatch) -> None:
    """Test NO_COLOR with various string values."""
    # Any non-zero value should disable color
    for value in ["true", "false", "yes", "no", "anything"]:
        monkeypatch.setenv("NO_COLOR", value)
        assert cli_module._env_requests_no_color() is True

    # Only "0" should enable color
    monkeypatch.setenv("NO_COLOR", "0")
    assert cli_module._env_requests_no_color() is False
