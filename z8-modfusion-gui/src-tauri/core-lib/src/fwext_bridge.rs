//! Safe, path-traversal-proof filesystem bridge for embedded Nikon Slot Manager.
//! All operations are strictly confined within the user-selected `card_root`.

use std::{
    fs::{self, File},
    io::Write,
    path::{Path, PathBuf},
};

use serde::Serialize;

use crate::appledouble::{is_paired_sidecar, remove_sidecar};

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct BridgeDirEntry {
    pub name: String,
    pub kind: String, // "file" | "directory"
}

fn safe_join(root: &Path, rel: &str) -> Result<PathBuf, String> {
    if !root.is_dir() {
        return Err(format!("目标存储卡目录不可访问: {}", root.display()));
    }
    let trimmed = rel.trim().trim_matches('/');
    if trimmed.is_empty() {
        return Ok(root.to_path_buf());
    }
    if trimmed.contains('\\') || trimmed.contains(':') {
        return Err(format!("非法相对路径: {rel}"));
    }
    let mut out = root.to_path_buf();
    for part in trimmed.split('/') {
        if part.is_empty() || part == "." || part == ".." {
            return Err(format!("路径包含非法片段: {rel}"));
        }
        out.push(part);
    }
    Ok(out)
}

pub fn list_dir(card_root: &Path, sub_rel: &str) -> Result<Vec<BridgeDirEntry>, String> {
    let dir = safe_join(card_root, sub_rel)?;
    if !dir.is_dir() {
        return Ok(Vec::new());
    }
    let mut entries = Vec::new();
    let rd = fs::read_dir(&dir)
        .map_err(|e| format!("读取目录失败 ({}): {e}", dir.display()))?;
    for entry in rd.flatten() {
        let path = entry.path();
        let Some(name) = path.file_name().and_then(|n| n.to_str()) else {
            continue;
        };
        if name.ends_with(".z8aio-tmp") || is_paired_sidecar(&path) {
            continue;
        }
        let kind = if path.is_dir() {
            "directory"
        } else if path.is_file() {
            "file"
        } else {
            continue;
        };
        entries.push(BridgeDirEntry {
            name: name.to_string(),
            kind: kind.to_string(),
        });
    }
    entries.sort_by(|a, b| a.name.cmp(&b.name));
    Ok(entries)
}

pub fn ensure_dir(card_root: &Path, sub_rel: &str) -> Result<(), String> {
    let dir = safe_join(card_root, sub_rel)?;
    fs::create_dir_all(&dir).map_err(|e| format!("创建目录失败 ({}): {e}", dir.display()))?;
    if dir != card_root {
        remove_sidecar(&dir);
    }
    Ok(())
}

pub fn read_file(card_root: &Path, rel_path: &str) -> Result<Vec<u8>, String> {
    let path = safe_join(card_root, rel_path)?;
    fs::read(&path).map_err(|e| format!("读取文件失败 ({}): {e}", path.display()))
}

pub fn write_file_atomic(card_root: &Path, rel_path: &str, data: &[u8]) -> Result<(), String> {
    let dest = safe_join(card_root, rel_path)?;
    if let Some(parent) = dest.parent() {
        fs::create_dir_all(parent)
            .map_err(|e| format!("创建父目录失败 ({}): {e}", parent.display()))?;
    }
    let fname = dest
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or_else(|| "非法目标文件名。".to_string())?;
    let tmp = dest.with_file_name(format!("{fname}.z8aio-tmp"));
    {
        let mut f = File::create(&tmp)
            .map_err(|e| format!("创建临时文件失败 ({}): {e}", tmp.display()))?;
        f.write_all(data)
            .and_then(|_| f.sync_all())
            .map_err(|e| {
                let _ = fs::remove_file(&tmp);
                format!("写入文件失败 ({}): {e}", dest.display())
            })?;
    }
    if dest.exists() {
        let _ = fs::remove_file(&dest);
    }
    fs::rename(&tmp, &dest).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        format!("保存文件失败 ({}): {e}", dest.display())
    })?;
    remove_sidecar(&dest);
    Ok(())
}

pub fn delete_file(card_root: &Path, rel_path: &str) -> Result<(), String> {
    let path = safe_join(card_root, rel_path)?;
    if path.is_file() {
        fs::remove_file(&path).map_err(|e| format!("删除文件失败 ({}): {e}", path.display()))?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;

    #[test]
    fn lists_writes_reads_deletes_and_blocks_traversal() {
        let dir = TempDir::new().unwrap();
        ensure_dir(dir.path(), "FWEXT").unwrap();
        write_file_atomic(dir.path(), "FWEXT/sc000001.rec", b"slot-data").unwrap();

        let root_entries = list_dir(dir.path(), "").unwrap();
        assert_eq!(
            root_entries,
            vec![BridgeDirEntry {
                name: "FWEXT".into(),
                kind: "directory".into()
            }]
        );

        let fwext_entries = list_dir(dir.path(), "FWEXT").unwrap();
        assert_eq!(
            fwext_entries,
            vec![BridgeDirEntry {
                name: "sc000001.rec".into(),
                kind: "file".into()
            }]
        );
        assert_eq!(read_file(dir.path(), "FWEXT/sc000001.rec").unwrap(), b"slot-data");

        delete_file(dir.path(), "FWEXT/sc000001.rec").unwrap();
        assert!(list_dir(dir.path(), "FWEXT").unwrap().is_empty());

        assert!(read_file(dir.path(), "../secret.txt").is_err());
        assert!(write_file_atomic(dir.path(), "FWEXT/../../evil.bin", b"x").is_err());
    }
}
