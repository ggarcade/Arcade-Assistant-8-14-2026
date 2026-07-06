using System;
using System.Reflection;
using Unbroken.LaunchBox.Plugins.Data;

namespace ArcadeAssistant.Plugin.Models
{
    /// <summary>
    /// Game metadata returned by the LaunchBox bridge.
    /// </summary>
    public class GameInfo
    {
        public string? Id { get; set; }
        public string? Title { get; set; }
        public string? Platform { get; set; }
        public string? Developer { get; set; }
        public string? Publisher { get; set; }
        public string? Genre { get; set; }
        public string? ReleaseDate { get; set; }
        public int? ReleaseYear { get; set; }
        public string? Notes { get; set; }
        public int? MaxPlayers { get; set; }
        public string? Series { get; set; }
        public string? VideoUrl { get; set; }
        public string? ApplicationPath { get; set; }
        public string? CommandLine { get; set; }
        public string? EmulatorId { get; set; }
        public string? FrontImagePath { get; set; }
        public string? ScreenshotImagePath { get; set; }
        public string? MarqueeImagePath { get; set; }
        public string? ClearLogoImagePath { get; set; }
        public string? VideoPath { get; set; }

        /// <summary>
        /// Creates a serializable snapshot from LaunchBox's in-memory game object.
        /// </summary>
        public static GameInfo FromLaunchBoxGame(IGame game)
        {
            if (game == null) throw new ArgumentNullException(nameof(game));

            return new GameInfo
            {
                Id = ReadString(game, "Id"),
                Title = ReadString(game, "Title"),
                Platform = ReadString(game, "Platform"),
                Developer = ReadString(game, "Developer"),
                Publisher = ReadString(game, "Publisher"),
                Genre = ReadString(game, "GenresString"),
                ReleaseDate = ReadDateString(game, "ReleaseDate"),
                ReleaseYear = ReadInt(game, "ReleaseYear"),
                Notes = ReadString(game, "Notes"),
                MaxPlayers = ReadInt(game, "MaxPlayers"),
                Series = ReadString(game, "Series"),
                VideoUrl = ReadString(game, "VideoUrl"),
                ApplicationPath = ReadString(game, "ApplicationPath"),
                CommandLine = ReadString(game, "CommandLine"),
                EmulatorId = ReadString(game, "EmulatorId"),
                FrontImagePath = ReadString(game, "FrontImagePath"),
                ScreenshotImagePath = ReadString(game, "ScreenshotImagePath"),
                MarqueeImagePath = ReadString(game, "MarqueeImagePath"),
                ClearLogoImagePath = ReadString(game, "ClearLogoImagePath"),
                VideoPath = ReadString(game, "VideoPath")
            };
        }

        private static object? ReadProperty(IGame game, string propertyName)
        {
            PropertyInfo? property = game.GetType().GetProperty(propertyName);
            return property?.GetValue(game);
        }

        private static string? ReadString(IGame game, string propertyName)
        {
            return ReadProperty(game, propertyName)?.ToString();
        }

        private static string? ReadDateString(IGame game, string propertyName)
        {
            object? value = ReadProperty(game, propertyName);
            return value is DateTime date ? date.ToString("o") : value?.ToString();
        }

        private static int? ReadInt(IGame game, string propertyName)
        {
            object? value = ReadProperty(game, propertyName);
            if (value == null) return null;
            if (value is int number) return number;
            if (int.TryParse(value.ToString(), out int parsed)) return parsed;
            return null;
        }
    }
}
