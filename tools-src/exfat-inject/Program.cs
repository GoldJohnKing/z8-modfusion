// 仅作 r17 历史归档，r31 请使用 tools-src/exfat-inject/build_r31_card.py。

using System;
using System.IO;
using System.Security.Cryptography;
using DiscUtils.ExFat.Internal.Filesystem;

// 用法: exfat-inject <分区镜像> <源目录> [目录名]
// 向 exFAT 分区镜像的根写入 <目录名>/（默认 FENESTRA）与其中全部文件，
// 写后回读做 SHA256 校验。只做纯用户态流写入，不挂载、不需特权。

var partitionPath = args[0];
var sourceDir = args[1];
var dirName = args.Length > 2 ? args[2] : "FENESTRA";

using (var stream = File.Open(partitionPath, FileMode.Open, FileAccess.ReadWrite, FileShare.Read))
using (var fs = new ExFatEntryFilesystem(stream))
{
    var root = fs.RootDirectory;

    var existing = fs.FindChild(root, dirName);
    if (existing is not null)
    {
        Console.Error.WriteLine($"ERROR: {dirName}/ already exists on the volume");
        return 2;
    }
    var dir = fs.CreateDirectory(root, dirName);
    Console.WriteLine($"created directory {dirName}/");

    foreach (var src in Directory.GetFiles(sourceDir))
    {
        var name = Path.GetFileName(src);
        var data = File.ReadAllBytes(src);
        using (var s = fs.CreateFile(dir, name))
        {
            s.Write(data, 0, data.Length);
        }

        var entry = fs.FindChild(dir, name);
        if (entry is null)
        {
            Console.Error.WriteLine($"ERROR: {name} not found after create");
            return 3;
        }
        using var rs = fs.OpenFile(entry, FileAccess.Read);
        using var sha = SHA256.Create();
        var digest = Convert.ToHexString(sha.ComputeHash(rs)).ToLowerInvariant();
        var want = Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant();
        Console.WriteLine($"{name} bytes={data.Length} sha256={digest} match={digest == want}");
        if (digest != want)
        {
            return 4;
        }
    }

    Console.WriteLine("final entries:");
    foreach (var e in fs.EnumerateFileSystemEntries(dir))
    {
        Console.WriteLine($"  {e.Name} len={e.Length}");
    }
}
Console.WriteLine("OK");
return 0;
