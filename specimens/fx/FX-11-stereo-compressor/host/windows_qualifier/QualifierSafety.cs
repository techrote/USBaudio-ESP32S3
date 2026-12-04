using System.Security.Cryptography;

namespace Fx11.WindowsQualifier;

internal static class QualifierSafety
{
    internal static void EnsureEmptyOutputDirectory(string directory)
    {
        if (Directory.Exists(directory))
        {
            if (Directory.EnumerateFileSystemEntries(directory).Any())
                throw new NonEmptyOutputDirectoryException(directory);
            return;
        }
        Directory.CreateDirectory(directory);
        if (Directory.EnumerateFileSystemEntries(directory).Any())
            throw new NonEmptyOutputDirectoryException(directory);
    }

    internal static bool VerifyNonEmptyOutputDirectoryGuard()
    {
        var directory = Path.Combine(Path.GetTempPath(), $"fx11-qualifier-self-check-{Guid.NewGuid():N}");
        try
        {
            Directory.CreateDirectory(directory);
            var sentinelPath = Path.Combine(directory, "existing-evidence.raw");
            var sentinel = Enumerable.Range(0, 257).Select(value => (byte)(value * 37)).ToArray();
            File.WriteAllBytes(sentinelPath, sentinel);
            var beforeFiles = Directory.EnumerateFiles(directory, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var beforeHash = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(sentinelPath)));
            var rejected = false;
            try { EnsureEmptyOutputDirectory(directory); }
            catch (NonEmptyOutputDirectoryException) { rejected = true; }
            var afterFiles = Directory.EnumerateFiles(directory, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var afterHash = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(sentinelPath)));
            return rejected && beforeFiles.SequenceEqual(afterFiles, StringComparer.OrdinalIgnoreCase) && beforeHash == afterHash;
        }
        finally
        {
            if (Directory.Exists(directory)) Directory.Delete(directory, recursive: true);
        }
    }
}

internal sealed class NonEmptyOutputDirectoryException(string directory)
    : IOException("The selected output directory is not empty; no files were written.")
{
    internal string DirectoryPath { get; } = directory;
}
