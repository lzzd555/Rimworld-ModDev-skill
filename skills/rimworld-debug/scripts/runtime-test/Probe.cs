using RimWorld;
using Verse;

namespace ModDevTest;

public sealed class Probe : GameComponent
{
    private bool started, finished;
    private int checks;
    private string data;

    public Probe(Game game) { }

    public override void GameComponentUpdate()
    {
        if (finished || Current.ProgramState != ProgramState.Playing || LongEventHandler.ShouldWaitForEvent)
            return;

        try
        {
            if (!started)
            {
                data = Environment.GetEnvironmentVariable("MODDEV_DATA");
                if (string.IsNullOrEmpty(data) ||
                    Path.TrimEndingDirectorySeparator(Path.GetFullPath(GenFilePaths.SaveDataFolderPath)) != data ||
                    File.ReadAllText(Path.Combine(data, "session")) != Session.Id)
                {
                    finished = true;
                    return;
                }
                started = true;
                Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
                Emit("START", Session.Id);
                Emit("VERSION", VersionControl.CurrentVersionStringWithRev);
                Check(VersionControl.CurrentMajor == 1 && VersionControl.CurrentMinor == 7, "RimWorld 1.7");
                var actual = LoadedModManager.RunningModsListForReading.Select(m => m.PackageId).ToArray();
                foreach (var id in actual) Emit("MOD", id);
                var expected = File.ReadAllLines(Path.Combine(data, "mods.list"));
                if (!actual.SequenceEqual(expected, StringComparer.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Unexpected mod list or order");
            }

            if (!Scenario.Step(Check)) return;
            if (checks <= 1) throw new InvalidOperationException("No scenario assertions");
            finished = true;
            Emit("DONE", Session.Id);
        }
        catch (Exception error)
        {
            finished = true;
            if (!started) return;
            Emit("FAIL", error.ToString());
        }
        if (finished) UnityEngine.Application.Quit();
    }

    private void Check(bool ok, string label)
    {
        if (!ok) throw new InvalidOperationException(label);
        checks++;
        Emit("PASS", label);
    }

    private void Emit(string kind, string value)
    {
        File.AppendAllText(Path.Combine(data, "probe.tsv"),
            $"{kind}\t{GenTicks.TicksGame}\t{value.ReplaceLineEndings(" ").Replace('\t', ' ')}\n");
    }
}
