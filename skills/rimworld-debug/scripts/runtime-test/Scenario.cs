using Verse;

namespace ModDevTest;

internal static class Scenario
{
    // Called on the game thread. Return false to wait for another frame.
    public static bool Step(Action<bool, string> check)
    {
        check(Current.Game != null, "Game loaded");
        check(Find.AnyPlayerHomeMap != null, "Player home map present");
        return true;
    }
}
