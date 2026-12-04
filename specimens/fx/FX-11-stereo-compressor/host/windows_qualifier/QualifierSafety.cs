using System.Security.Cryptography;

namespace Fx11.WindowsQualifier;

internal static class QualifierSafety
{
    internal static string PrepareOutputDirectory(
        string requestedPath,
        Func<string, IEnumerable<string>>? enumerateEntries = null)
    {
        string fullPath;
        try { fullPath = Path.GetFullPath(requestedPath); }
        catch (Exception exception) when (IsCatchable(exception))
        {
            throw new OutputDirectoryPreflightException(requestedPath, exception.GetType().Name);
        }

        try
        {
            EnsureEmpty(fullPath, enumerateEntries ?? Directory.EnumerateFileSystemEntries);
            return fullPath;
        }
        catch (OutputDirectoryPreflightException)
        {
            throw;
        }
        catch (Exception exception) when (IsCatchable(exception))
        {
            throw new OutputDirectoryPreflightException(fullPath, exception.GetType().Name);
        }
    }

    private static void EnsureEmpty(string directory, Func<string, IEnumerable<string>> enumerateEntries)
    {
        if (Directory.Exists(directory))
        {
            if (enumerateEntries(directory).Any())
                throw new OutputDirectoryPreflightException(directory, "NonEmptyDirectory");
            return;
        }

        Directory.CreateDirectory(directory);
        if (enumerateEntries(directory).Any())
            throw new OutputDirectoryPreflightException(directory, "NonEmptyDirectory");
    }

    internal static OutputDirectorySelfCheck VerifyOutputDirectoryPreflight()
    {
        var root = Path.Combine(Path.GetTempPath(), $"fx11-qualifier-self-check-{Guid.NewGuid():N}");
        try
        {
            Directory.CreateDirectory(root);

            var nonEmptyDirectory = Path.Combine(root, "nonempty");
            Directory.CreateDirectory(nonEmptyDirectory);
            var sentinelPath = Path.Combine(nonEmptyDirectory, "existing-evidence.raw");
            var sentinel = Enumerable.Range(0, 257).Select(value => (byte)(value * 37)).ToArray();
            File.WriteAllBytes(sentinelPath, sentinel);
            var beforeEntries = Directory.EnumerateFileSystemEntries(nonEmptyDirectory, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var beforeHash = Sha256(sentinelPath);
            var nonEmptyRejected = false;
            try { _ = PrepareOutputDirectory(nonEmptyDirectory); }
            catch (OutputDirectoryPreflightException exception)
            {
                nonEmptyRejected = exception.Outcome == "NOT-RUN" && exception.FailureType == "NonEmptyDirectory" &&
                    exception.DirectoryPath == Path.GetFullPath(nonEmptyDirectory);
            }
            var afterEntries = Directory.EnumerateFileSystemEntries(nonEmptyDirectory, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var afterHash = Sha256(sentinelPath);
            var nonEmptyPreserved = nonEmptyRejected &&
                beforeEntries.SequenceEqual(afterEntries, StringComparer.OrdinalIgnoreCase) && beforeHash == afterHash;

            var existingFile = Path.Combine(root, "not-a-directory.raw");
            File.WriteAllBytes(existingFile, sentinel);
            var fileHash = Sha256(existingFile);
            var fileTargetRejected = false;
            try { _ = PrepareOutputDirectory(existingFile); }
            catch (OutputDirectoryPreflightException exception)
            {
                fileTargetRejected = exception.Outcome == "NOT-RUN" &&
                    (exception.FailureType is "IOException" or "UnauthorizedAccessException") &&
                    exception.DirectoryPath == Path.GetFullPath(existingFile);
            }
            var invalidTargetPreserved = fileTargetRejected && File.Exists(existingFile) && fileHash == Sha256(existingFile);

            var enumerationDirectory = Path.Combine(root, "enumeration-error");
            Directory.CreateDirectory(enumerationDirectory);
            var enumerationSentinelPath = Path.Combine(enumerationDirectory, "existing-capture.raw");
            File.WriteAllBytes(enumerationSentinelPath, sentinel);
            var enumerationEntriesBefore = Directory.EnumerateFileSystemEntries(enumerationDirectory, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var enumerationSentinelHash = Sha256(enumerationSentinelPath);
            var enumerationFailureRejected = false;
            try
            {
                _ = PrepareOutputDirectory(enumerationDirectory,
                    _ => throw new UnauthorizedAccessException("Synthetic enumeration denial for offline self-check."));
            }
            catch (OutputDirectoryPreflightException exception)
            {
                enumerationFailureRejected = exception.Outcome == "NOT-RUN" &&
                    exception.FailureType == "UnauthorizedAccessException" &&
                    exception.DirectoryPath == Path.GetFullPath(enumerationDirectory);
            }
            var enumerationEntriesAfter = Directory.EnumerateFileSystemEntries(enumerationDirectory, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var enumerationFailurePreserved = enumerationFailureRejected &&
                enumerationEntriesBefore.SequenceEqual(enumerationEntriesAfter, StringComparer.OrdinalIgnoreCase) &&
                enumerationSentinelHash == Sha256(enumerationSentinelPath);

            var beforeInvalidPathEntries = Directory.EnumerateFileSystemEntries(root, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var invalidPathRejected = false;
            try { _ = PrepareOutputDirectory(string.Empty); }
            catch (OutputDirectoryPreflightException exception)
            {
                invalidPathRejected = exception.Outcome == "NOT-RUN" && exception.FailureType == "ArgumentException" &&
                    exception.DirectoryPath.Length == 0;
            }
            var afterInvalidPathEntries = Directory.EnumerateFileSystemEntries(root, "*", SearchOption.AllDirectories)
                .Order(StringComparer.OrdinalIgnoreCase).ToArray();
            var invalidPathPreserved = invalidPathRejected &&
                beforeInvalidPathEntries.SequenceEqual(afterInvalidPathEntries, StringComparer.OrdinalIgnoreCase) &&
                fileHash == Sha256(existingFile);

            var emptyDirectory = Path.Combine(root, "empty");
            var preparedEmptyPath = PrepareOutputDirectory(emptyDirectory);
            var emptyAccepted = preparedEmptyPath == Path.GetFullPath(emptyDirectory) &&
                Directory.Exists(emptyDirectory) && !Directory.EnumerateFileSystemEntries(emptyDirectory).Any();

            return new OutputDirectorySelfCheck(nonEmptyPreserved, invalidTargetPreserved,
                enumerationFailurePreserved, invalidPathPreserved, emptyAccepted);
        }
        finally
        {
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }

    private static string Sha256(string path) =>
        Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path)));

    private static bool IsCatchable(Exception exception) =>
        exception is not OutOfMemoryException and not StackOverflowException and not AccessViolationException;
}

internal readonly record struct OutputDirectorySelfCheck(
    bool NonEmptyDirectoryPreserved,
    bool InvalidTargetPreserved,
    bool EnumerationFailurePreserved,
    bool InvalidPathPreserved,
    bool EmptyDirectoryAccepted);

internal sealed class OutputDirectoryPreflightException(string directory, string failureType)
    : IOException($"Output directory preflight failed ({failureType}); no run was started and no files were written.")
{
    internal string DirectoryPath { get; } = directory;
    internal string FailureType { get; } = failureType;
    internal string Outcome => "NOT-RUN";
}
