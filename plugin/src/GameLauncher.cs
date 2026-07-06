using System;
using System.Collections.Generic;
using System.Linq;
using Unbroken.LaunchBox.Plugins;
using Unbroken.LaunchBox.Plugins.Data;
using ArcadeAssistant.Plugin.Models;

namespace ArcadeAssistant.Plugin
{
    /// <summary>
    /// Wrapper around LaunchBox Plugin API for game operations
    /// </summary>
        public static class GameLauncher
        {
            private const int MAX_SEARCH_RESULTS = 50;

        /// <summary>
        /// Search for games by title (case-insensitive partial match)
        /// </summary>
        public static List<GameInfo> SearchGames(string query)
        {
            try
            {
                var allGames = PluginHelper.DataManager.GetAllGames();

                if (allGames == null)
                {
                    Console.WriteLine("[GameLauncher] DataManager returned null");
                    return new List<GameInfo>();
                }

                var matches = allGames
                    .Where(g => g != null && g.Title != null &&
                               g.Title.IndexOf(query, StringComparison.OrdinalIgnoreCase) >= 0)
                    // Validate required fields (ID, Title, Platform)
                    .Where(g => !string.IsNullOrEmpty(g.Id) &&
                               !string.IsNullOrEmpty(g.Title) &&
                               !string.IsNullOrEmpty(g.Platform))
                    .OrderBy(g => g.Title)
                    .Take(MAX_SEARCH_RESULTS)
                        .Select(GameInfo.FromLaunchBoxGame)
                        .ToList();

                    Console.WriteLine($"[GameLauncher] Found {matches.Count()} games matching '{query}'");
                    return matches;
                }
            catch (Exception ex)
            {
                Console.WriteLine($"[GameLauncher] Search error: {ex.Message}");
                return new List<GameInfo>();
            }
        }

        /// <summary>
        /// Launch a game by its LaunchBox ID
        /// </summary>
        public static bool LaunchGame(string gameId)
        {
            try
            {
                var game = PluginHelper.DataManager.GetGameById(gameId);

                if (game == null)
                {
                    Console.WriteLine($"[GameLauncher] Game not found: {gameId}");
                    return false;
                }

                Console.WriteLine($"[GameLauncher] Launching: {game.Title} ({game.Platform})");

                    PluginHelper.LaunchBoxMainViewModel.PlayGame(game, null, null, string.Empty);

                    return true;
                }
            catch (Exception ex)
            {
                Console.WriteLine($"[GameLauncher] Launch error: {ex.Message}");
                return false;
            }
        }

        /// <summary>
        /// Get all unique platforms in the library
        /// </summary>
        public static List<string> ListPlatforms()
        {
            try
            {
                var allGames = PluginHelper.DataManager.GetAllGames();

                if (allGames == null)
                {
                    Console.WriteLine("[GameLauncher] DataManager returned null");
                    return new List<string>();
                }

                    var platforms = allGames
                        // Validate required fields before extracting platform
                        .Where(g => g != null &&
                                   !string.IsNullOrEmpty(g.Id) &&
                                   !string.IsNullOrEmpty(g.Title) &&
                                   !string.IsNullOrEmpty(g.Platform))
                        .Select(g => g.Platform)
                        .Distinct()
                        .OrderBy(p => p)
                        .ToList();

                    Console.WriteLine($"[GameLauncher] Found {platforms.Count()} platforms");
                    return platforms;
                }
            catch (Exception ex)
            {
                Console.WriteLine($"[GameLauncher] Platform list error: {ex.Message}");
                return new List<string>();
            }
        }

        /// <summary>
        /// Get all unique genres in the library
        /// </summary>
        public static List<string> ListGenres()
        {
            try
            {
                var allGames = PluginHelper.DataManager.GetAllGames();

                if (allGames == null)
                {
                    Console.WriteLine("[GameLauncher] DataManager returned null");
                    return new List<string>();
                }

                    var genres = allGames
                        // Validate required fields before extracting genre
                        .Where(g => g != null &&
                                   !string.IsNullOrEmpty(g.Id) &&
                                   !string.IsNullOrEmpty(g.Title) &&
                                   !string.IsNullOrEmpty(g.Platform))
                        .Select(g => GameInfo.FromLaunchBoxGame(g).Genre)
                        .Where(s => !string.IsNullOrWhiteSpace(s))
                        .SelectMany(s => s.Split(new[]{","}, StringSplitOptions.RemoveEmptyEntries))
                        .Select(s => s.Trim())
                        .Where(s => s.Length > 0)
                        .Distinct(StringComparer.OrdinalIgnoreCase)
                        .OrderBy(g => g)
                        .ToList();

                    Console.WriteLine($"[GameLauncher] Found {genres.Count()} genres");
                    return genres;
                }
            catch (Exception ex)
            {
                Console.WriteLine($"[GameLauncher] Genre list error: {ex.Message}");
                return new List<string>();
            }
        }
    }
}
