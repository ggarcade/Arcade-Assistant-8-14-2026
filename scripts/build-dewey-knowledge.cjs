/**
 * build-dewey-knowledge.cjs
 *
 * WHAT: Builds Dewey's knowledge-base table of contents -- a hierarchical XML
 * (dewey_knowledge_base.xml) plus a compact machine JSON (dewey_knowledge_index.json)
 * that map every artwork-bearing game to its LaunchBox metadata and its on-disk
 * image/video file paths.
 *
 * WHY: The existing media index (backend/data/dewey_image_index.json) is
 * folder/filename-derived only -- it has NO developer/genre/series/ratings/notes
 * and no series or genre grouping. This builder joins that already-scanned index
 * with LaunchBox platform metadata to produce a queryable knowledge base for Dewey
 * and other agents, without re-walking the ~252k-file artwork tree.
 *
 * APPROACH (architect-approved 2026-06-16): REUSE the existing image index as the
 * artwork source (no second tree scan), and write outputs to ignored local
 * state by default. This does NOT replace any existing source file.
 *
 * Reference (real builder, since the spec's named scripts/build-dewey-catalog.cjs
 * does not exist): tools/build_dewey_image_index.py defines the title_key /
 * image_type_key normalization this script mirrors exactly so the join lines up.
 *
 * Run: node scripts/build-dewey-knowledge.cjs
 *      node scripts/build-dewey-knowledge.cjs --output-dir C:\Temp\dewey-kb-test
 * No external dependencies (Node built-ins only). LaunchBox files are READ-ONLY.
 */

'use strict';

const fs = require('fs');
const path = require('path');

const LOG_PREFIX = '[DeweyKB]';
const SCHEMA_VERSION = 1;

// Repo root is the parent of scripts/. Outputs and the source index live in-repo.
const REPO_ROOT = path.resolve(__dirname, '..');
const INDEX_JSON_PATH = path.join(REPO_ROOT, 'backend', 'data', 'dewey_image_index.json');
const DEFAULT_OUTPUT_DIR = path.join(REPO_ROOT, '.aa', 'state', 'dewey_knowledge');
const OUTPUT_XML_NAME = 'dewey_knowledge_base.xml';
const OUTPUT_JSON_NAME = 'dewey_knowledge_index.json';

// The Dewey artwork library folder name (matches tools/build_dewey_image_index.py).
const IMAGE_LIBRARY_NAME = 'Dewey Images Artwork for Arcade Assistant General Questions';

// image_type_key (normalized folder name) -> XML element name for the <Images> block.
// Unmapped types are emitted losslessly as <Image type="..."> so nothing is dropped
// (the source index carries 100+ image_type values; this names the common ones).
const IMAGE_TYPE_ELEMENT = {
    'arcade cabinet': 'Cabinet',
    'arcade marquee': 'Marquee',
    'arcade control panel': 'ControlPanel',
    'arcade circuit board': 'CircuitBoard',
    'arcade controls information': 'ControlsInfo',
    'clear logo': 'ClearLogo',
    'box front': 'BoxFront',
    'box back': 'BoxBack',
    'box 3d': 'Box3D',
    'box spine': 'BoxSpine',
    'cart front': 'CartFront',
    'cart back': 'CartBack',
    'cart 3d': 'Cart3D',
    'disc': 'Disc',
    'screenshot gameplay': 'Screenshot',
    'screenshot game title': 'TitleScreen',
    'screenshot game over': 'GameOver',
    'screenshot high scores': 'HighScores',
    'screenshot game select': 'GameSelect',
    'advertisement flyer front': 'FlyerFront',
    'advertisement flyer back': 'FlyerBack',
    'banner': 'Banner',
    'steam banner': 'SteamBanner',
    'fanart background': 'Fanart',
};

// Artwork "platform" folders that hold LaunchBox UI assets, not games. Excluded so
// they do not become bogus <Game> entries.
const NON_GAME_PLATFORMS = new Set([
    'Media Packs',
    'Platform Icons',
    'Playlists',
    'Startup',
    'Platforms',
    'Platform Categories',
]);

// Verified artwork-folder -> LaunchBox platform-name aliases (normalized keys).
// WHY: the Dewey artwork tree labels MAME arcade art "Arcade" while LaunchBox names
// that platform "Arcade MAME"; without this alias every arcade game whose title
// aligns would still miss its metadata. Keep this list to VERIFIED mismatches only.
const PLATFORM_ALIAS = {
    'arcade': 'arcade mame',
};

function parseArgs(argv) {
    const options = { outputDir: DEFAULT_OUTPUT_DIR };
    for (let i = 0; i < argv.length; i += 1) {
        const arg = argv[i];
        if (arg === '--output-dir') {
            const value = argv[i + 1];
            if (!value || value.startsWith('--')) {
                throw new Error('--output-dir requires a directory path');
            }
            options.outputDir = path.resolve(value);
            i += 1;
            continue;
        }
        if (arg.startsWith('--output-dir=')) {
            const value = arg.slice('--output-dir='.length).trim();
            if (!value) {
                throw new Error('--output-dir requires a directory path');
            }
            options.outputDir = path.resolve(value);
            continue;
        }
        if (arg === '--help' || arg === '-h') {
            options.help = true;
            continue;
        }
        throw new Error('Unknown argument: ' + arg);
    }
    return options;
}

function printUsage() {
    console.log('Usage: node scripts/build-dewey-knowledge.cjs [--output-dir <directory>]');
    console.log('Default output dir:', DEFAULT_OUTPUT_DIR);
}

/**
 * WHAT: Lowercase, drop non-alphanumeric (keep spaces), collapse whitespace.
 * WHY: Mirrors normalize_key() in tools/build_dewey_image_index.py so keys match.
 */
function normalizeKey(value) {
    const lowered = String(value == null ? '' : value).toLowerCase();
    return lowered.replace(/[^a-z0-9\s]/g, '').replace(/\s+/g, ' ').trim();
}

/**
 * WHAT: Strip a trailing media index ("-01") and any trailing hex/uuid suffix.
 * WHY: Mirrors strip_media_index_and_uuid() so a filename and a clean title both
 * reduce to the same title_key (e.g. "Pac-Man-01.png" and "Pac-Man" -> "pacman").
 */
function stripMediaIndexAndUuid(value) {
    const stem = String(value == null ? '' : value).replace(/\.[^.]+$/, '');
    const withoutIndex = stem.replace(/([._-]|\s)\d{1,3}$/i, '');
    return withoutIndex.replace(/\.[0-9a-f-]{8,}$/i, '');
}

/**
 * WHAT: Remove a trailing parenthetical variant such as " (USA)".
 * WHY: Mirrors strip_trailing_parenthetical_variant() in the Python builder.
 */
function stripTrailingParenthetical(value) {
    return String(value == null ? '' : value).replace(/\s*\([^)]*\)\s*$/, '').trim();
}

/**
 * WHAT: Produce the canonical title_key for a filename OR a LaunchBox title.
 * WHY: Mirrors normalize_media_title_key() so LaunchBox titles join to the index's
 * filename-derived title_key without a second normalization dialect.
 */
function normalizeTitleKey(value) {
    const base = path.basename(String(value == null ? '' : value));
    return normalizeKey(stripTrailingParenthetical(stripMediaIndexAndUuid(base)));
}

/**
 * WHAT: Escape a value for safe inclusion as XML text/attribute content, stripping
 * characters that are illegal in XML 1.0.
 * WHY: Output must be valid XML for any parser; index titles/paths are raw (unescaped).
 */
function escapeXml(value) {
    return String(value == null ? '' : value)
        .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&apos;');
}

/**
 * WHAT: Decode the basic XML entities back to plain text.
 * WHY: LaunchBox XML values are already escaped; decoding first (then re-escaping on
 * emit) keeps a single, consistent escaping pass and avoids double-escaping "&amp;".
 */
function decodeXmlEntities(value) {
    return String(value == null ? '' : value)
        .replace(/&lt;/g, '<')
        .replace(/&gt;/g, '>')
        .replace(/&quot;/g, '"')
        .replace(/&apos;/g, "'")
        .replace(/&#(\d+);/g, (match, code) => String.fromCodePoint(parseInt(code, 10)))
        .replace(/&amp;/g, '&');
}

/**
 * WHAT: Extract the first <tag>...</tag> inner text from an XML block (decoded).
 * WHY: Dependency-free LaunchBox parsing; returns '' for self-closing/empty tags.
 */
function extractTag(block, tag) {
    const match = block.match(new RegExp('<' + tag + '>([\\s\\S]*?)</' + tag + '>'));
    if (!match) {
        return '';
    }
    return decodeXmlEntities(match[1]).trim();
}

/**
 * WHAT: Parse a LaunchBox platform XML string into an array of game metadata objects.
 * WHY: Regex split on <Game> blocks (same technique as the gateway's launchboxIndex.js)
 * keeps this dependency-free; LaunchBox files are large but read one at a time.
 */
function parsePlatformXml(xmlText) {
    const games = [];
    const blocks = xmlText.split('<Game>');
    for (let i = 1; i < blocks.length; i += 1) {
        const endIndex = blocks[i].indexOf('</Game>');
        if (endIndex === -1) {
            continue;
        }
        const block = blocks[i].slice(0, endIndex);
        const title = extractTag(block, 'Title');
        const platform = extractTag(block, 'Platform');
        if (!title || !platform) {
            continue;
        }
        const releaseDate = extractTag(block, 'ReleaseDate');
        const yearMatch = releaseDate.match(/(\d{4})/);
        games.push({
            title,
            platform,
            databaseId: extractTag(block, 'DatabaseID'),
            launchboxId: extractTag(block, 'ID'),
            developer: extractTag(block, 'Developer'),
            publisher: extractTag(block, 'Publisher'),
            genre: extractTag(block, 'Genre'),
            releaseYear: yearMatch ? yearMatch[1] : '',
            series: extractTag(block, 'Series'),
            maxPlayers: extractTag(block, 'MaxPlayers'),
            playMode: extractTag(block, 'PlayMode'),
            communityRating: extractTag(block, 'CommunityStarRating'),
            communityVotes: extractTag(block, 'CommunityStarRatingTotalVotes'),
            wikipediaUrl: extractTag(block, 'WikipediaURL'),
            notes: extractTag(block, 'Notes'),
        });
    }
    return games;
}

/**
 * WHAT: Build a (title_key + platform_key) -> metadata map plus a title_key-only
 * fallback map, from every LaunchBox platform XML in the Platforms directory.
 * WHY: Lets each artwork game look up its metadata; the fallback covers cases where
 * the artwork folder name and the LaunchBox platform name normalize differently.
 */
function loadLaunchboxMetadata(platformsDir) {
    const byPlatformKey = new Map();
    const allGames = [];

    if (!platformsDir || !fs.existsSync(platformsDir)) {
        console.warn(LOG_PREFIX, 'LaunchBox Platforms directory not found at', platformsDir,
            '- building knowledge base WITHOUT metadata enrichment (artwork-only).');
        return { byPlatformKey, allGames, platformFileCount: 0 };
    }

    const xmlFiles = fs.readdirSync(platformsDir).filter((name) => name.toLowerCase().endsWith('.xml'));
    for (const name of xmlFiles) {
        const filePath = path.join(platformsDir, name);
        let xmlText;
        try {
            xmlText = fs.readFileSync(filePath, 'utf-8');
        } catch (readError) {
            console.warn(LOG_PREFIX, 'Failed to read platform XML', name, '- skipping it.', readError.message);
            continue;
        }
        const games = parsePlatformXml(xmlText);
        for (const game of games) {
            const titleKey = normalizeTitleKey(game.title);
            const platformKey = normalizeKey(game.platform);
            if (!titleKey) {
                continue;
            }
            game.titleKey = titleKey;
            game.platformKey = platformKey;
            allGames.push(game);
            const compositeKey = titleKey + '::' + platformKey;
            if (!byPlatformKey.has(compositeKey)) {
                byPlatformKey.set(compositeKey, game);
            }
        }
    }
    console.log(LOG_PREFIX, 'Parsed LaunchBox metadata:', allGames.length, 'games from', xmlFiles.length, 'platform XML files.');
    return { byPlatformKey, allGames, platformFileCount: xmlFiles.length };
}

/**
 * WHAT: Group the existing image index entries into one record per
 * (platform + title_key), bucketing image paths by image_type_key and collecting
 * videos separately.
 * WHY: The index is a flat per-file list; the knowledge base is per-game, so we fold
 * many media rows into each game's <Images>/<Videos>.
 */
function groupArtworkByGame(entries) {
    const games = new Map();
    for (const entry of entries) {
        const titleKey = entry.title_key;
        const platform = entry.platform;
        if (!titleKey || !platform) {
            continue;
        }
        // Skip LaunchBox UI asset folders (not games) and AppleDouble macOS junk
        // files (._name) that leak into the artwork tree as bogus titles.
        if (NON_GAME_PLATFORMS.has(platform) || (entry.filename && entry.filename.startsWith('._'))) {
            continue;
        }
        const compositeKey = platform + '::' + titleKey;
        let game = games.get(compositeKey);
        if (!game) {
            game = {
                platform,
                titleKey,
                displayTitle: entry.game_title || titleKey,
                imagesByType: new Map(),
                videos: [],
                imageCount: 0,
            };
            games.set(compositeKey, game);
        }
        if (entry.image_type_key === 'video') {
            game.videos.push({ path: entry.relative_path, region: entry.region || '' });
            continue;
        }
        let bucket = game.imagesByType.get(entry.image_type_key);
        if (!bucket) {
            bucket = { imageType: entry.image_type, paths: [] };
            game.imagesByType.set(entry.image_type_key, bucket);
        }
        bucket.paths.push({ path: entry.relative_path, region: entry.region || '' });
        game.imageCount += 1;
    }
    return games;
}

/**
 * WHAT: Compute the boolean resource flags for quick agent checks.
 * WHY: Lets an agent test HasControlPanel without walking the <Images> tree.
 */
function computeResourceFlags(imagesByType) {
    const typeKeys = Array.from(imagesByType.keys());
    const hasPrefix = (prefix) => typeKeys.some((key) => key.startsWith(prefix));
    return {
        HasCabinet: imagesByType.has('arcade cabinet'),
        HasMarquee: imagesByType.has('arcade marquee'),
        HasControlPanel: imagesByType.has('arcade control panel'),
        HasCircuitBoard: imagesByType.has('arcade circuit board'),
        HasScreenshots: hasPrefix('screenshot'),
        HasFlyers: hasPrefix('advertisement flyer'),
        HasBoxArt: hasPrefix('box '),
    };
}

/**
 * WHAT: Assemble the full per-game records (artwork-bearing first, then
 * metadata-only games that have no artwork), merging index artwork with metadata.
 * WHY: Single source the XML and JSON writers both consume; keeps edge-case handling
 * (artwork-only / metadata-only / loose-platform fallback) in one place.
 */
function assembleGames(artworkGames, metadata) {
    const records = [];
    const matchedTitlePlatform = new Set();

    for (const game of artworkGames.values()) {
        const rawPlatformKey = normalizeKey(game.platform);
        // Apply a verified platform alias (artwork Arcade -> LaunchBox Arcade MAME) so
        // metadata joins on the SAME platform. NO title-only fallback: matching a title
        // across platforms attaches wrong metadata (the Atari 2600 Pac-Man onto the
        // Arcade Pac-Man), which is a lie.
        const platformKey = PLATFORM_ALIAS[rawPlatformKey] || rawPlatformKey;
        const meta = metadata.byPlatformKey.get(game.titleKey + '::' + platformKey) || null;
        if (meta) {
            matchedTitlePlatform.add(meta.titleKey + '::' + meta.platformKey);
        }
        records.push(buildRecord(game, meta));
    }

    // Metadata-only games: present in LaunchBox but with no artwork in the index.
    for (const meta of metadata.allGames) {
        const key = meta.titleKey + '::' + meta.platformKey;
        if (matchedTitlePlatform.has(key)) {
            continue;
        }
        records.push(buildRecord(null, meta));
        matchedTitlePlatform.add(key);
    }

    records.sort((a, b) => {
        if (a.platform !== b.platform) {
            return a.platform.localeCompare(b.platform);
        }
        return a.title.localeCompare(b.title);
    });
    return records;
}

/**
 * WHAT: Build one normalized game record from an artwork group and/or metadata.
 * WHY: Produces the shape both writers emit; either input may be null (artwork-only
 * or metadata-only).
 */
function buildRecord(artwork, meta) {
    const title = (meta && meta.title) || (artwork && artwork.displayTitle) || '';
    const platform = (artwork && artwork.platform) || (meta && meta.platform) || '';
    const imagesByType = artwork ? artwork.imagesByType : new Map();
    const flags = computeResourceFlags(imagesByType);
    const imageCount = artwork ? artwork.imageCount : 0;
    const videos = artwork ? artwork.videos : [];

    const images = [];
    for (const [typeKey, bucket] of imagesByType) {
        const element = IMAGE_TYPE_ELEMENT[typeKey] || null;
        for (const item of bucket.paths) {
            images.push({
                element,
                imageType: bucket.imageType,
                imageTypeKey: typeKey,
                path: item.path,
                region: item.region,
            });
        }
    }

    return {
        title,
        platform,
        databaseId: meta ? meta.databaseId : '',
        launchboxId: meta ? meta.launchboxId : '',
        developer: meta ? meta.developer : '',
        publisher: meta ? meta.publisher : '',
        genre: meta ? meta.genre : '',
        releaseYear: meta ? meta.releaseYear : '',
        series: meta ? meta.series : '',
        maxPlayers: meta ? meta.maxPlayers : '',
        playMode: meta ? meta.playMode : '',
        communityRating: meta ? meta.communityRating : '',
        communityVotes: meta ? meta.communityVotes : '',
        wikipediaUrl: meta ? meta.wikipediaUrl : '',
        notes: meta ? meta.notes : '',
        hasArtwork: imageCount > 0 || videos.length > 0,
        hasMetadata: Boolean(meta),
        flags,
        images,
        videos,
        imageCount,
        videoCount: videos.length,
    };
}

/**
 * WHAT: Render the hierarchical knowledge-base XML string.
 * WHY: A human-auditable, XPath-queryable table of contents; this is the primary
 * artifact agents and humans read.
 */
function renderXml(records, summary, generatedAt) {
    const lines = [];
    lines.push('<?xml version="1.0" encoding="utf-8" standalone="yes"?>');
    lines.push('<!--');
    lines.push('  DEWEY KNOWLEDGE BASE - Master Table of Contents');
    lines.push('');
    lines.push('  Primary lookup index for Dewey and all Arcade Assistant agents. Maps every');
    lines.push('  artwork-bearing game (plus LaunchBox metadata-only games) to its metadata');
    lines.push('  and its on-disk media paths. Image/video paths are relative to the AA drive');
    lines.push('  root recorded in <Summary><DriveRoot>.');
    lines.push('');
    lines.push('  Generated by: scripts/build-dewey-knowledge.cjs');
    lines.push('  Generated at: ' + generatedAt);
    lines.push('');
    lines.push('  DO NOT EDIT MANUALLY - this file is auto-generated.');
    lines.push('  To update: node scripts/build-dewey-knowledge.cjs');
    lines.push('-->');
    lines.push('<DeweyKnowledgeBase>');

    // Schema
    lines.push('  <Schema version="' + SCHEMA_VERSION + '">');
    const schemaFields = [
        ['Title', 'string', 'Game title (LaunchBox Title when matched, else filename-derived).'],
        ['Platform', 'string', 'Platform name matching the artwork folder structure.'],
        ['DatabaseID', 'string', 'LaunchBox database ID for cross-referencing.'],
        ['LaunchBoxID', 'string', 'LaunchBox per-game GUID (the <ID> element).'],
        ['Developer', 'string', 'Developer from LaunchBox metadata.'],
        ['Publisher', 'string', 'Publisher from LaunchBox metadata.'],
        ['Genre', 'string', 'Genre from LaunchBox metadata.'],
        ['ReleaseYear', 'string', 'Four-digit year parsed from LaunchBox ReleaseDate.'],
        ['Series', 'string', 'Franchise/series name from LaunchBox metadata.'],
        ['MaxPlayers', 'string', 'Maximum players from LaunchBox metadata, when present.'],
        ['PlayMode', 'string', 'Play mode from LaunchBox metadata.'],
        ['CommunityRating', 'string', 'LaunchBox CommunityStarRating (0-5).'],
        ['CommunityVotes', 'string', 'LaunchBox CommunityStarRatingTotalVotes.'],
        ['WikipediaURL', 'string', 'Wikipedia URL from LaunchBox metadata.'],
        ['Notes', 'string', 'Description/notes from LaunchBox metadata.'],
        ['Images', 'element', 'Child elements per image type; text is a drive-root-relative path.'],
        ['Videos', 'element', 'Child <Video> elements; text is a drive-root-relative path.'],
        ['HasCabinet', 'boolean', 'True when an Arcade - Cabinet image exists.'],
        ['HasMarquee', 'boolean', 'True when an Arcade - Marquee image exists.'],
        ['HasControlPanel', 'boolean', 'True when an Arcade - Control Panel image exists.'],
        ['HasCircuitBoard', 'boolean', 'True when an Arcade - Circuit Board image exists.'],
        ['HasScreenshots', 'boolean', 'True when any Screenshot image exists.'],
        ['HasFlyers', 'boolean', 'True when any Advertisement Flyer image exists.'],
        ['HasBoxArt', 'boolean', 'True when any Box image exists.'],
        ['DeweyNotes', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['InputType', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['JoystickDirections', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['ButtonCount', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['CabinetType', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['MonitorOrientation', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['PersonalLore', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['CollectorTips', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['FamilyFriendly', 'string', 'Reserved for future AI enrichment (empty in v1).'],
        ['ArcadeConnection', 'string', 'Reserved for future AI enrichment (empty in v1).'],
    ];
    for (const [name, type, description] of schemaFields) {
        lines.push('    <Field name="' + escapeXml(name) + '" type="' + escapeXml(type)
            + '" description="' + escapeXml(description) + '" />');
    }
    lines.push('  </Schema>');

    // Summary
    lines.push('  <Summary>');
    lines.push('    <TotalGames>' + summary.totalGames + '</TotalGames>');
    lines.push('    <GamesWithArtwork>' + summary.gamesWithArtwork + '</GamesWithArtwork>');
    lines.push('    <GamesMetadataOnly>' + summary.gamesMetadataOnly + '</GamesMetadataOnly>');
    lines.push('    <TotalImages>' + summary.totalImages + '</TotalImages>');
    lines.push('    <TotalVideos>' + summary.totalVideos + '</TotalVideos>');
    lines.push('    <TotalPlatforms>' + summary.platforms.length + '</TotalPlatforms>');
    lines.push('    <GeneratedAt>' + escapeXml(generatedAt) + '</GeneratedAt>');
    lines.push('    <SourceIndex>backend/data/dewey_image_index.json</SourceIndex>');
    lines.push('    <DriveRoot>' + escapeXml(summary.driveRoot) + '</DriveRoot>');
    lines.push('    <ArtworkRoot>' + escapeXml(summary.artworkRoot) + '</ArtworkRoot>');
    lines.push('  </Summary>');

    // Platforms
    lines.push('  <Platforms>');
    for (const platform of summary.platforms) {
        lines.push('    <Platform name="' + escapeXml(platform.name) + '" gameCount="' + platform.gameCount
            + '" imageCount="' + platform.imageCount + '" />');
    }
    lines.push('  </Platforms>');

    // Genres
    lines.push('  <Genres>');
    for (const genre of summary.genres) {
        lines.push('    <Genre name="' + escapeXml(genre.name) + '" gameCount="' + genre.gameCount + '" />');
    }
    lines.push('  </Genres>');

    // Series
    lines.push('  <Series>');
    for (const seriesGroup of summary.series) {
        lines.push('    <SeriesGroup name="' + escapeXml(seriesGroup.name) + '">');
        for (const ref of seriesGroup.games) {
            lines.push('      <GameRef title="' + escapeXml(ref.title) + '" platform="' + escapeXml(ref.platform) + '" />');
        }
        lines.push('    </SeriesGroup>');
    }
    lines.push('  </Series>');

    // Games
    lines.push('  <Games>');
    for (const record of records) {
        lines.push('    <Game>');
        lines.push('      <Title>' + escapeXml(record.title) + '</Title>');
        lines.push('      <Platform>' + escapeXml(record.platform) + '</Platform>');
        lines.push('      <DatabaseID>' + escapeXml(record.databaseId) + '</DatabaseID>');
        lines.push('      <LaunchBoxID>' + escapeXml(record.launchboxId) + '</LaunchBoxID>');
        lines.push('      <Developer>' + escapeXml(record.developer) + '</Developer>');
        lines.push('      <Publisher>' + escapeXml(record.publisher) + '</Publisher>');
        lines.push('      <Genre>' + escapeXml(record.genre) + '</Genre>');
        lines.push('      <ReleaseYear>' + escapeXml(record.releaseYear) + '</ReleaseYear>');
        lines.push('      <Series>' + escapeXml(record.series) + '</Series>');
        lines.push('      <MaxPlayers>' + escapeXml(record.maxPlayers) + '</MaxPlayers>');
        lines.push('      <PlayMode>' + escapeXml(record.playMode) + '</PlayMode>');
        lines.push('      <CommunityRating>' + escapeXml(record.communityRating) + '</CommunityRating>');
        lines.push('      <CommunityVotes>' + escapeXml(record.communityVotes) + '</CommunityVotes>');
        lines.push('      <WikipediaURL>' + escapeXml(record.wikipediaUrl) + '</WikipediaURL>');
        lines.push('      <Notes>' + escapeXml(record.notes) + '</Notes>');

        lines.push('      <Images>');
        for (const image of record.images) {
            const elementName = image.element || 'Image';
            const regionAttr = image.region ? (' region="' + escapeXml(image.region) + '"') : '';
            const typeAttr = image.element ? '' : (' type="' + escapeXml(image.imageType) + '"');
            lines.push('        <' + elementName + typeAttr + regionAttr + '>' + escapeXml(image.path) + '</' + elementName + '>');
        }
        lines.push('      </Images>');

        if (record.videos.length > 0) {
            lines.push('      <Videos>');
            for (const video of record.videos) {
                lines.push('        <Video>' + escapeXml(video.path) + '</Video>');
            }
            lines.push('      </Videos>');
        }

        lines.push('      <HasCabinet>' + record.flags.HasCabinet + '</HasCabinet>');
        lines.push('      <HasMarquee>' + record.flags.HasMarquee + '</HasMarquee>');
        lines.push('      <HasControlPanel>' + record.flags.HasControlPanel + '</HasControlPanel>');
        lines.push('      <HasCircuitBoard>' + record.flags.HasCircuitBoard + '</HasCircuitBoard>');
        lines.push('      <HasScreenshots>' + record.flags.HasScreenshots + '</HasScreenshots>');
        lines.push('      <HasFlyers>' + record.flags.HasFlyers + '</HasFlyers>');
        lines.push('      <HasBoxArt>' + record.flags.HasBoxArt + '</HasBoxArt>');
        lines.push('      <HasArtwork>' + record.hasArtwork + '</HasArtwork>');

        // Future AI enrichment fields (intentionally empty in v1).
        lines.push('      <DeweyNotes></DeweyNotes>');
        lines.push('      <InputType></InputType>');
        lines.push('      <JoystickDirections></JoystickDirections>');
        lines.push('      <ButtonCount></ButtonCount>');
        lines.push('      <CabinetType></CabinetType>');
        lines.push('      <MonitorOrientation></MonitorOrientation>');
        lines.push('      <PersonalLore></PersonalLore>');
        lines.push('      <CollectorTips></CollectorTips>');
        lines.push('      <FamilyFriendly></FamilyFriendly>');
        lines.push('      <ArcadeConnection></ArcadeConnection>');
        lines.push('    </Game>');
    }
    lines.push('  </Games>');
    lines.push('</DeweyKnowledgeBase>');
    lines.push('');
    return lines.join('\n');
}

/**
 * WHAT: Build the compact JSON index (a machine-friendly mirror of the records).
 * WHY: Fast to load programmatically; omits the empty v1 enrichment placeholders.
 */
function buildJsonIndex(records, summary, generatedAt) {
    return {
        schemaVersion: SCHEMA_VERSION,
        generatedAt,
        source: 'backend/data/dewey_image_index.json',
        driveRoot: summary.driveRoot,
        artworkRoot: summary.artworkRoot,
        summary: {
            totalGames: summary.totalGames,
            gamesWithArtwork: summary.gamesWithArtwork,
            gamesMetadataOnly: summary.gamesMetadataOnly,
            totalImages: summary.totalImages,
            totalVideos: summary.totalVideos,
            totalPlatforms: summary.platforms.length,
        },
        platforms: summary.platforms,
        genres: summary.genres,
        games: records.map((record) => ({
            title: record.title,
            platform: record.platform,
            databaseId: record.databaseId,
            launchboxId: record.launchboxId,
            developer: record.developer,
            publisher: record.publisher,
            genre: record.genre,
            releaseYear: record.releaseYear,
            series: record.series,
            maxPlayers: record.maxPlayers,
            playMode: record.playMode,
            communityRating: record.communityRating,
            communityVotes: record.communityVotes,
            wikipediaUrl: record.wikipediaUrl,
            notes: record.notes,
            hasArtwork: record.hasArtwork,
            flags: record.flags,
            images: record.images.map((image) => ({
                type: image.imageType,
                typeKey: image.imageTypeKey,
                path: image.path,
                region: image.region,
            })),
            videos: record.videos.map((video) => video.path),
            imageCount: record.imageCount,
            videoCount: record.videoCount,
        })),
    };
}

/**
 * WHAT: Compute platform/genre/series indexes and totals from the assembled records.
 * WHY: The <Platforms>/<Genres>/<Series> navigation sections plus <Summary> counts.
 */
function buildSummary(records, driveRoot, artworkRoot) {
    const platformMap = new Map();
    const genreMap = new Map();
    const seriesMap = new Map();
    let totalImages = 0;
    let totalVideos = 0;
    let gamesWithArtwork = 0;
    let gamesMetadataOnly = 0;

    for (const record of records) {
        totalImages += record.imageCount;
        totalVideos += record.videoCount;
        if (record.hasArtwork) {
            gamesWithArtwork += 1;
        } else {
            gamesMetadataOnly += 1;
        }

        const platform = record.platform || 'Unknown';
        const platformEntry = platformMap.get(platform) || { name: platform, gameCount: 0, imageCount: 0 };
        platformEntry.gameCount += 1;
        platformEntry.imageCount += record.imageCount;
        platformMap.set(platform, platformEntry);

        if (record.genre) {
            // LaunchBox genres can be semicolon-delimited; index each genre separately.
            for (const genre of record.genre.split(';').map((value) => value.trim()).filter(Boolean)) {
                genreMap.set(genre, (genreMap.get(genre) || 0) + 1);
            }
        }

        if (record.series) {
            const group = seriesMap.get(record.series) || { name: record.series, games: [] };
            group.games.push({ title: record.title, platform: record.platform });
            seriesMap.set(record.series, group);
        }
    }

    const platforms = Array.from(platformMap.values()).sort((a, b) => b.gameCount - a.gameCount);
    const genres = Array.from(genreMap.entries())
        .map(([name, gameCount]) => ({ name, gameCount }))
        .sort((a, b) => b.gameCount - a.gameCount);
    const series = Array.from(seriesMap.values()).sort((a, b) => a.name.localeCompare(b.name));

    return {
        totalGames: records.length,
        gamesWithArtwork,
        gamesMetadataOnly,
        totalImages,
        totalVideos,
        platforms,
        genres,
        series,
        driveRoot,
        artworkRoot,
    };
}

/**
 * WHAT: Orchestrate the build: load index, join metadata, assemble, render, write.
 * WHY: Single entry point; fails loud with context if the source index is missing.
 */
function main() {
    const startedAt = Date.now();
    let options;
    try {
        options = parseArgs(process.argv.slice(2));
    } catch (argError) {
        console.error(LOG_PREFIX, argError.message);
        printUsage();
        process.exitCode = 1;
        return;
    }
    if (options.help) {
        printUsage();
        return;
    }

    const outputDir = options.outputDir;
    const outputXmlPath = path.join(outputDir, OUTPUT_XML_NAME);
    const outputJsonPath = path.join(outputDir, OUTPUT_JSON_NAME);

    console.log(LOG_PREFIX, 'Starting Dewey knowledge base build.');
    console.log(LOG_PREFIX, 'Output directory:', outputDir);

    if (!fs.existsSync(INDEX_JSON_PATH)) {
        console.error(LOG_PREFIX, 'Source image index not found at', INDEX_JSON_PATH);
        console.error(LOG_PREFIX, 'Build the image index first: python tools/build_dewey_image_index.py');
        process.exitCode = 1;
        return;
    }

    console.log(LOG_PREFIX, 'Loading source index (large file, this can take a few seconds)...');
    let indexPayload;
    try {
        indexPayload = JSON.parse(fs.readFileSync(INDEX_JSON_PATH, 'utf-8'));
    } catch (parseError) {
        console.error(LOG_PREFIX, 'Source image index is not valid JSON:', INDEX_JSON_PATH, parseError.message);
        process.exitCode = 1;
        return;
    }

    const manifest = indexPayload.manifest || {};
    const entries = Array.isArray(indexPayload.entries) ? indexPayload.entries : [];
    if (entries.length === 0) {
        console.error(LOG_PREFIX, 'Source index has zero entries - aborting rather than writing an empty knowledge base.');
        process.exitCode = 1;
        return;
    }
    console.log(LOG_PREFIX, 'Loaded', entries.length, 'media entries from the source index.');

    // Derive the AA drive root and LaunchBox Platforms dir from the index manifest,
    // so this stays consistent with whatever root the index was built against.
    const artworkRootInfo = (manifest.scanned_roots || []).find((root) => root.source_tree === 'dewey_artwork');
    const artworkRoot = artworkRootInfo ? artworkRootInfo.path : '';
    const driveRoot = artworkRoot ? path.dirname(artworkRoot) : '';
    const platformsDir = driveRoot ? path.join(driveRoot, 'LaunchBox', 'Data', 'Platforms') : '';
    if (!driveRoot) {
        console.warn(LOG_PREFIX, 'Could not derive drive root from the index manifest; metadata enrichment may be skipped.');
    }

    const metadata = loadLaunchboxMetadata(platformsDir);
    const artworkGames = groupArtworkByGame(entries);
    console.log(LOG_PREFIX, 'Grouped artwork into', artworkGames.size, 'games with media.');

    const records = assembleGames(artworkGames, metadata);
    const generatedAt = new Date().toISOString();
    const summary = buildSummary(records, driveRoot, artworkRoot);

    const xml = renderXml(records, summary, generatedAt);
    const jsonIndex = buildJsonIndex(records, summary, generatedAt);

    try {
        fs.mkdirSync(outputDir, { recursive: true });
        fs.writeFileSync(outputXmlPath, xml, 'utf-8');
        fs.writeFileSync(outputJsonPath, JSON.stringify(jsonIndex, null, 2), 'utf-8');
    } catch (writeError) {
        console.error(LOG_PREFIX, 'Failed to write knowledge base outputs:', writeError.message);
        process.exitCode = 1;
        return;
    }

    const elapsedSeconds = ((Date.now() - startedAt) / 1000).toFixed(1);
    const xmlSizeMb = (Buffer.byteLength(xml, 'utf-8') / (1024 * 1024)).toFixed(1);
    console.log(LOG_PREFIX, 'Done in', elapsedSeconds + 's.');
    console.log(LOG_PREFIX, 'Games:', summary.totalGames,
        '(withArtwork=' + summary.gamesWithArtwork + ', metadataOnly=' + summary.gamesMetadataOnly + ')');
    console.log(LOG_PREFIX, 'Images:', summary.totalImages, 'Videos:', summary.totalVideos,
        'Platforms:', summary.platforms.length, 'Genres:', summary.genres.length, 'Series:', summary.series.length);
    console.log(LOG_PREFIX, 'Wrote XML:', outputXmlPath, '(' + xmlSizeMb + ' MB)');
    console.log(LOG_PREFIX, 'Wrote JSON:', outputJsonPath);
}

main();
