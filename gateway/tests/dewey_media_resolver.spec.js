import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from '@jest/globals';

let tempRoot;
let originalDriveRoot;
let originalDeweyImageIndexPath;
let originalDeweyKnowledgeIndexPath;
let resolvePreferredMedia;
let resolveAllArcadeMedia;
let scanTextForArcadeTitles;
let buildConsoleMediaBundle;
let initIndex;
let extractSubjectMatch;
let extractDeweyArtworkSubjectMatch;
let getPlatformAmbiguityForSubject;
let getPreferredPlatformsFromQuery;

const makeAsset = (relativePath) => {
  const fullPath = path.join(tempRoot, relativePath);
  fs.mkdirSync(path.dirname(fullPath), { recursive: true });
  fs.writeFileSync(fullPath, 'fixture');
};

const makeDeweyArtworkEntry = ({
  platform,
  imageType,
  filename,
  titleKey,
  mediaKind = 'image',
}) => ({
  platform,
  image_type: imageType,
  image_type_key: imageType.toLowerCase().replace(/[^a-z0-9\s]/g, '').replace(/\s+/g, ' ').trim(),
  region: '',
  filename,
  game_title: filename.replace(/\.[^.]+$/, ''),
  title_key: titleKey,
  relative_path: path.posix.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    platform,
    imageType,
    filename,
  ),
  source_tree: 'dewey_artwork',
  media_kind: mediaKind,
});

const game = (title) => ({
  title,
  platform: 'Arcade MAME',
  publisher: 'Williams',
  developer: 'Williams',
  releaseDate: '1982-01-01',
  notes: 'Fixture arcade game.',
});

const consoleGame = (title, platform) => ({
  title,
  platform,
  publisher: '',
  developer: '',
  releaseDate: '',
  notes: 'Fixture console game.',
});

const knowledgeGame = ({
  title,
  platform = 'Sony Playstation',
  developer = 'Fixture Developer',
  publisher = 'Fixture Publisher',
  genre = 'Action',
  releaseYear = '1998',
  notes = 'Fixture Dewey KB entry.',
  imageTypes = ['Box - Front'],
  videos = [],
}) => ({
  title,
  platform,
  developer,
  publisher,
  genre,
  releaseYear,
  series: '',
  maxPlayers: '',
  notes,
  hasArtwork: imageTypes.length > 0,
  images: imageTypes.map(type => ({
    type,
    typeKey: type.toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim(),
    path: path.posix.join(
      'Dewey Images Artwork for Arcade Assistant General Questions',
      platform,
      type,
      `${title}-01.png`,
    ),
    region: '',
  })),
  videos,
  imageCount: imageTypes.length,
  videoCount: videos.length,
});

const makePlatformXml = () => {
  const platformsDir = path.join(tempRoot, 'LaunchBox', 'Data', 'Platforms');
  fs.mkdirSync(platformsDir, { recursive: true });
  fs.writeFileSync(path.join(platformsDir, 'Arcade MAME.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\puckman.zip</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>Original maze chase arcade game.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1980-10-26</ReleaseDate>
    <Title>Pac Man</Title>
    <Genre>Maze / Collect</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\25pacmano.zip</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>This is an arcade machine with Pac-Man, Ms. Pac-Man and Galaga.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Namco / Cosmodog</Publisher>
    <ReleaseDate>2005-01-01</ReleaseDate>
    <Title>Pac-Man: 25th Anniversary Edition</Title>
    <Genre>MultiGame / Compilation</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\mspacman.zip</ApplicationPath>
    <Developer>General Computer Corporation</Developer>
    <Notes>Standalone Ms. Pac-Man arcade sequel.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Midway</Publisher>
    <ReleaseDate>1982-01-13</ReleaseDate>
    <Title>Ms. Pac-Man</Title>
    <Genre>Maze / Collect</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\galaga.zip</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>Classic fixed shooter that followed Galaxian.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1981-09-01</ReleaseDate>
    <Title>Galaga</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\nbajam.zip</ApplicationPath>
    <Developer>Midway</Developer>
    <Notes>Two-on-two arcade basketball cabinet.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Midway</Publisher>
    <ReleaseDate>1993-04-01</ReleaseDate>
    <Title>NBA Jam</Title>
    <Genre>Sports</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\rampage.zip</ApplicationPath>
    <Developer>Bally Midway</Developer>
    <Notes>Original Rampage arcade cabinet fixture for Lynx override checks.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Bally Midway</Publisher>
    <ReleaseDate>1986-01-01</ReleaseDate>
    <Title>Rampage</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\rungun.zip</ApplicationPath>
    <Developer>Konami</Developer>
    <Notes>Konami arcade basketball cabinet.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Konami</Publisher>
    <ReleaseDate>1993-01-01</ReleaseDate>
    <Title>Run and Gun</Title>
    <Genre>Sports</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\theend.zip</ApplicationPath>
    <Developer>Konami</Developer>
    <Notes>Short generic title fixture for related scan false positives.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Konami</Publisher>
    <ReleaseDate>1980-01-01</ReleaseDate>
    <Title>The End</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\asteroid.zip</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Vector arcade shooter fixture for related-title scanning.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1979-11-01</ReleaseDate>
    <Title>Asteroids</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\sf.zip</ApplicationPath>
    <Developer>Capcom</Developer>
    <Notes>Original Street Fighter arcade game.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Capcom</Publisher>
    <ReleaseDate>1987-01-01</ReleaseDate>
    <Title>Street Fighter</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\sf2.zip</ApplicationPath>
    <Developer>Capcom</Developer>
    <Notes>Street Fighter II arcade original.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Capcom</Publisher>
    <ReleaseDate>1991-02-05</ReleaseDate>
    <Title>Street Fighter II: The World Warrior</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\1942.zip</ApplicationPath>
    <Developer>Capcom</Developer>
    <Notes>Standalone numbered arcade shooter.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Capcom</Publisher>
    <ReleaseDate>1984-12-01</ReleaseDate>
    <Title>1942</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\starwars.zip</ApplicationPath>
    <Developer>Midway</Developer>
    <Notes>Atari color vector arcade game with a flight yoke controller.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1983-05-01</ReleaseDate>
    <Title>Star Wars</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\swa.zip</ApplicationPath>
    <Developer>Sega</Developer>
    <Notes>Sega Model 1 polygon Star Wars arcade cabinet.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1993-01-01</ReleaseDate>
    <Title>Star Wars Arcade</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\fallback.zip</ApplicationPath>
    <Developer>Test Dev</Developer>
    <Notes>Arcade record intentionally has no media fixtures.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Test Pub</Publisher>
    <ReleaseDate>1992-01-01</ReleaseDate>
    <Title>Fallback Fighter</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\robocharm.zip</ApplicationPath>
    <Developer>Fixture Works</Developer>
    <Notes>Fictional discussion-title fixture.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Fixture Works</Publisher>
    <ReleaseDate>1989-01-01</ReleaseDate>
    <Title>RoboCharm</Title>
    <Genre>Puzzle</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\vs_smb.zip</ApplicationPath>
    <Developer>Nintendo</Developer>
    <Notes>Nintendo VS. System arcade variant.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1986-01-01</ReleaseDate>
    <Title>Vs. Super Mario Bros.</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\mario.zip</ApplicationPath>
    <Developer>Nintendo</Developer>
    <Notes>Earlier 1983 arcade plumber game.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1983-07-14</ReleaseDate>
    <Title>Mario Bros.</Title>
    <Genre>Platform</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Atari Lynx.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\california-games.lnx</ApplicationPath>
    <Developer>Epyx</Developer>
    <Notes>Atari Lynx pack-in sports fixture.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1989-01-01</ReleaseDate>
    <Title>California Games</Title>
    <Genre>Sports</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\blue-lightning.lnx</ApplicationPath>
    <Developer>Epyx</Developer>
    <Notes>Atari Lynx flight action fixture.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1989-01-01</ReleaseDate>
    <Title>Blue Lightning</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\rampage.lnx</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari Lynx home version of Rampage fixture.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Rampage</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\klax.lnx</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari Lynx puzzle fixture.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Klax</Title>
    <Genre>Puzzle</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\double-dragon.lnx</ApplicationPath>
    <Developer>Technos Japan</Developer>
    <Notes>Atari Lynx beat em up fixture with no manual.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Telegames</Publisher>
    <ReleaseDate>1993-01-01</ReleaseDate>
    <Title>Double Dragon</Title>
    <Genre>Beat em up</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\raiden.lnx</ApplicationPath>
    <Developer>Imagitec Design</Developer>
    <Notes>Atari Lynx shooter fixture with no manual.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1993-01-01</ReleaseDate>
    <Title>Raiden</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\AtariLynx\\nfl-football.lnx</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari Lynx sports fixture with no manual.</Notes>
    <Platform>Atari Lynx</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1992-01-01</ReleaseDate>
    <Title>NFL Football</Title>
    <Genre>Sports</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Atari 2600.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Atari2600\\pacman.a26</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 2600 home version of Pac-Man fixture.</Notes>
    <Platform>Atari 2600</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1982-03-16</ReleaseDate>
    <Title>Pac-Man</Title>
    <Genre>Maze</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari2600\\space-invaders.a26</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 2600 home version of Space Invaders fixture.</Notes>
    <Platform>Atari 2600</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1980-01-01</ReleaseDate>
    <Title>Space Invaders</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari2600\\asteroids.a26</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 2600 home version of Asteroids fixture.</Notes>
    <Platform>Atari 2600</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1981-01-01</ReleaseDate>
    <Title>Asteroids</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari2600\\adventure.a26</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 2600 adventure game fixture.</Notes>
    <Platform>Atari 2600</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1980-01-01</ReleaseDate>
    <Title>Adventure</Title>
    <Genre>Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari2600\\donkey-kong.a26</ApplicationPath>
    <Developer>Coleco</Developer>
    <Notes>Atari 2600 home version of Donkey Kong fixture.</Notes>
    <Platform>Atari 2600</Platform>
    <Publisher>Coleco</Publisher>
    <ReleaseDate>1982-01-01</ReleaseDate>
    <Title>Donkey Kong</Title>
    <Genre>Platform</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Atari 7800.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Atari7800\\galaga.a78</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 7800 home version of Galaga fixture.</Notes>
    <Platform>Atari 7800</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1984-01-01</ReleaseDate>
    <Title>Galaga</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari7800\\food-fight.a78</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 7800 home version of Food Fight fixture.</Notes>
    <Platform>Atari 7800</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1986-01-01</ReleaseDate>
    <Title>Food Fight</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari7800\\robotron-2084.a78</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 7800 home version of Robotron: 2084 fixture.</Notes>
    <Platform>Atari 7800</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1987-01-01</ReleaseDate>
    <Title>Robotron: 2084</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari7800\\donkey-kong.a78</ApplicationPath>
    <Developer>Nintendo</Developer>
    <Notes>Atari 7800 home version of Donkey Kong fixture.</Notes>
    <Platform>Atari 7800</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1988-01-01</ReleaseDate>
    <Title>Donkey Kong</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Atari7800\\super-huey.a78</ApplicationPath>
    <Developer>Cosmi</Developer>
    <Notes>Atari 7800 helicopter simulator fixture with no manual.</Notes>
    <Platform>Atari 7800</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1989-01-01</ReleaseDate>
    <Title>Super Huey UH-1X</Title>
    <Genre>Simulation</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Nintendo Entertainment System.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\smb.nes</ApplicationPath>
    <Developer>Nintendo</Developer>
    <Notes>Home-console Super Mario Bros. game.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1985-09-13</ReleaseDate>
    <Title>Super Mario Bros.</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\pacman.nes</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>NES home version of Pac-Man fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Tengen</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Pac-Man</Title>
    <Genre>Maze</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\smb2.nes</ApplicationPath>
    <Developer>Nintendo</Developer>
    <Notes>Home-console Super Mario Bros. sequel.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1988-10-09</ReleaseDate>
    <Title>Super Mario Bros. 2</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\smb3.nes</ApplicationPath>
    <Developer>Nintendo EAD</Developer>
    <Notes>Home-console Super Mario Bros. 3 game.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1988-10-23</ReleaseDate>
    <Title>Super Mario Bros. 3</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\zelda.nes</ApplicationPath>
    <Developer>Nintendo</Developer>
    <Notes>Original NES adventure game fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1986-02-21</ReleaseDate>
    <Title>The Legend of Zelda</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\stadium.nes</ApplicationPath>
    <Developer>Human Entertainment</Developer>
    <Notes>NES Family Fun Fitness title fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Bandai</Publisher>
    <ReleaseDate>1986-12-23</ReleaseDate>
    <Title>Stadium Events</Title>
    <Genre>Sports</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\little-samson.nes</ApplicationPath>
    <Developer>Takeru</Developer>
    <Notes>NES action platformer fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Taito</Publisher>
    <ReleaseDate>1992-06-26</ReleaseDate>
    <Title>Little Samson</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\panic-restaurant.nes</ApplicationPath>
    <Developer>EIM</Developer>
    <Notes>NES action game fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Taito</Publisher>
    <ReleaseDate>1992-08-01</ReleaseDate>
    <Title>Panic Restaurant</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\cheetahmen2.nes</ApplicationPath>
    <Developer>Active Enterprises</Developer>
    <Notes>Unlicensed NES sequel fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Active Enterprises</Publisher>
    <ReleaseDate>1992-01-01</ReleaseDate>
    <Title>Cheetahmen II</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\ducktales.nes</ApplicationPath>
    <Developer>Capcom</Developer>
    <Notes>NES Disney platformer fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>Capcom</Publisher>
    <ReleaseDate>1989-09-01</ReleaseDate>
    <Title>DuckTales</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NES\\rollerball.nes</ApplicationPath>
    <Developer>HAL Laboratory</Developer>
    <Notes>NES pinball video game fixture.</Notes>
    <Platform>Nintendo Entertainment System</Platform>
    <Publisher>HAL Laboratory</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Rollerball</Title>
    <Genre>Pinball</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Sony PSP Minis.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\PSPMinis\\ice-road-truckers.iso</ApplicationPath>
    <Developer>Slitherine</Developer>
    <Notes>History Channel PSP Minis game.</Notes>
    <Platform>Sony PSP Minis</Platform>
    <Publisher>Digital Tales</Publisher>
    <ReleaseDate>2010-01-01</ReleaseDate>
    <Title>History: Ice Road Truckers</Title>
    <Genre>Driving</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Nintendo Game Boy.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\tetris.gb</ApplicationPath>
    <Developer>Bullet-Proof Software</Developer>
    <Notes>Original Game Boy puzzle fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1989-06-14</ReleaseDate>
    <Title>Tetris</Title>
    <Genre>Puzzle</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\super-mario-land.gb</ApplicationPath>
    <Developer>Nintendo R&D1</Developer>
    <Notes>Original Game Boy Mario platformer fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1989-04-21</ReleaseDate>
    <Title>Super Mario Land</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\super-mario-land-2.gb</ApplicationPath>
    <Developer>Nintendo R&D1</Developer>
    <Notes>Second original Game Boy Mario platformer fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1992-10-21</ReleaseDate>
    <Title>Super Mario Land 2: 6 Golden Coins</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\links-awakening.gb</ApplicationPath>
    <Developer>Nintendo EAD</Developer>
    <Notes>Original Game Boy Zelda fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1993-06-06</ReleaseDate>
    <Title>The Legend of Zelda: Link's Awakening</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\metroid-ii.gb</ApplicationPath>
    <Developer>Nintendo R&D1</Developer>
    <Notes>Original Game Boy Metroid fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1991-11-01</ReleaseDate>
    <Title>Metroid II: Return of Samus</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\kirbys-dream-land.gb</ApplicationPath>
    <Developer>HAL Laboratory</Developer>
    <Notes>Original Game Boy Kirby fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1992-04-27</ReleaseDate>
    <Title>Kirby's Dream Land</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\donkey-kong.gb</ApplicationPath>
    <Developer>Nintendo EAD</Developer>
    <Notes>Original Game Boy Donkey Kong fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1994-06-14</ReleaseDate>
    <Title>Donkey Kong</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\pac-man.gb</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>Original Game Boy Pac-Man fixture.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1991-11-29</ReleaseDate>
    <Title>Pac-Man</Title>
    <Genre>Maze</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GB\\sf2.gb</ApplicationPath>
    <Developer>Capcom</Developer>
    <Notes>Portable Street Fighter II port.</Notes>
    <Platform>Nintendo Game Boy</Platform>
    <Publisher>Capcom</Publisher>
    <ReleaseDate>1995-08-11</ReleaseDate>
    <Title>Street Fighter II</Title>
    <Genre>Fighting</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Daphne.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Daphne\\lair.daphne</ApplicationPath>
    <Developer>Cinematronics</Developer>
    <Notes>Original laserdisc arcade game.</Notes>
    <Platform>Daphne</Platform>
    <Publisher>Cinematronics</Publisher>
    <ReleaseDate>1983-06-19</ReleaseDate>
    <Title>Dragon's Lair</Title>
    <Genre>Laserdisc</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Daphne\\lair2.daphne</ApplicationPath>
    <Developer>Cinematronics</Developer>
    <Notes>Sequel laserdisc arcade game.</Notes>
    <Platform>Daphne</Platform>
    <Publisher>Cinematronics</Publisher>
    <ReleaseDate>1991-01-01</ReleaseDate>
    <Title>Dragon's Lair II: Time Warp</Title>
    <Genre>Laserdisc</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Sega Naomi.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Naomi\\crzytaxi.zip</ApplicationPath>
    <Developer>Hitmaker</Developer>
    <Notes>Original Naomi arcade release.</Notes>
    <Platform>Sega Naomi</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1999-01-01</ReleaseDate>
    <Title>Crazy Taxi</Title>
    <Genre>Driving / Race</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Sega Dreamcast.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Dreamcast\\crazy-taxi.chd</ApplicationPath>
    <Developer>Hitmaker</Developer>
    <Notes>Home conversion of the arcade game.</Notes>
    <Platform>Sega Dreamcast</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>2000-01-01</ReleaseDate>
    <Title>Crazy Taxi</Title>
    <Genre>Driving</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Dreamcast\\sonic-adventure.chd</ApplicationPath>
    <Developer>Sonic Team</Developer>
    <Notes>Dreamcast Sonic launch-era fixture.</Notes>
    <Platform>Sega Dreamcast</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1999-09-09</ReleaseDate>
    <Title>Sonic Adventure</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Dreamcast\\soulcalibur.chd</ApplicationPath>
    <Developer>Project Soul</Developer>
    <Notes>Dreamcast weapon fighter fixture.</Notes>
    <Platform>Sega Dreamcast</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1999-09-09</ReleaseDate>
    <Title>Soulcalibur</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Dreamcast\\jet-set-radio.chd</ApplicationPath>
    <Developer>Smilebit</Developer>
    <Notes>Dreamcast graffiti action fixture with no local video snap.</Notes>
    <Platform>Sega Dreamcast</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>2000-06-29</ReleaseDate>
    <Title>Jet Set Radio</Title>
    <Genre>Action</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Nintendo GameCube.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\GameCube\\mario-kart-double-dash.iso</ApplicationPath>
    <Developer>Nintendo EAD</Developer>
    <Notes>GameCube Mario Kart fixture used to prove active GBA context wins.</Notes>
    <Platform>Nintendo GameCube</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2003-11-07</ReleaseDate>
    <Title>Mario Kart: Double Dash!!</Title>
    <Genre>Racing</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Nintendo Wii U.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Nintendo Wii U\\mario-kart-8.wud</ApplicationPath>
    <Developer>Nintendo EAD</Developer>
    <Notes>Installed Wii U racing fixture used to prove base Wii U is playable.</Notes>
    <Platform>Nintendo Wii U</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2014-05-30</ReleaseDate>
    <Title>Mario Kart 8</Title>
    <Genre>Racing</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Nintendo Wii U\\breath-of-the-wild.wud</ApplicationPath>
    <Developer>Nintendo EPD</Developer>
    <Notes>Installed Wii U adventure fixture used to prove Wii U does not fall to Switch.</Notes>
    <Platform>Nintendo Wii U</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2017-03-03</ReleaseDate>
    <Title>The Legend of Zelda: Breath of the Wild</Title>
    <Genre>Action / Adventure</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'NEC TurboGrafx-16.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\NEC TurboGrafx-16\\bonks-adventure.pce</ApplicationPath>
    <Developer>Red Company</Developer>
    <Notes>TurboGrafx-16 mascot platformer fixture.</Notes>
    <Platform>NEC TurboGrafx-16</Platform>
    <Publisher>NEC</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Bonk's Adventure</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NEC TurboGrafx-16\\blazing-lazers.pce</ApplicationPath>
    <Developer>Compile</Developer>
    <Notes>TurboGrafx-16 vertical shooter fixture.</Notes>
    <Platform>NEC TurboGrafx-16</Platform>
    <Publisher>Hudson Soft</Publisher>
    <ReleaseDate>1989-08-29</ReleaseDate>
    <Title>Blazing Lazers</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NEC TurboGrafx-16\\rtype.pce</ApplicationPath>
    <Developer>Irem</Developer>
    <Notes>TurboGrafx-16 home version of R-Type fixture.</Notes>
    <Platform>NEC TurboGrafx-16</Platform>
    <Publisher>NEC</Publisher>
    <ReleaseDate>1989-01-01</ReleaseDate>
    <Title>R-Type</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NEC TurboGrafx-16\\splatterhouse.pce</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>TurboGrafx-16 arcade conversion fixture.</Notes>
    <Platform>NEC TurboGrafx-16</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Splatterhouse</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NEC TurboGrafx-16\\galaga-90.pce</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>TurboGrafx-16 Galaga sequel fixture.</Notes>
    <Platform>NEC TurboGrafx-16</Platform>
    <Publisher>NEC</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Galaga '90</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\NEC TurboGrafx-16\\devils-crush.pce</ApplicationPath>
    <Developer>Compile</Developer>
    <Notes>TurboGrafx-16 pinball fixture with no manual.</Notes>
    <Platform>NEC TurboGrafx-16</Platform>
    <Publisher>NEC</Publisher>
    <ReleaseDate>1990-01-01</ReleaseDate>
    <Title>Devil's Crush: Naxat Pinball</Title>
    <Genre>Pinball</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Sega Genesis.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\dragon_slayer.md</ApplicationPath>
    <Developer>Nihon Falcom</Developer>
    <Notes>Real home-console Dragon Slayer title.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1992-01-01</ReleaseDate>
    <Title>Dragon Slayer</Title>
    <Genre>Role-Playing</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\sonic.md</ApplicationPath>
    <Developer>Sonic Team</Developer>
    <Notes>Sega Genesis Sonic fixture.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1991-06-23</ReleaseDate>
    <Title>Sonic the Hedgehog</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\streets-of-rage-2.md</ApplicationPath>
    <Developer>Ancient</Developer>
    <Notes>Sega Genesis beat-em-up fixture.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1992-12-20</ReleaseDate>
    <Title>Streets of Rage 2</Title>
    <Genre>Beat 'em Up</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\mortal-kombat.md</ApplicationPath>
    <Developer>Probe</Developer>
    <Notes>Sega Genesis fighting game fixture.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Acclaim</Publisher>
    <ReleaseDate>1993-09-13</ReleaseDate>
    <Title>Mortal Kombat</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\nbajam.md</ApplicationPath>
    <Developer>Iguana Entertainment</Developer>
    <Notes>Sega Genesis home version of NBA Jam fixture.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Acclaim</Publisher>
    <ReleaseDate>1994-03-04</ReleaseDate>
    <Title>NBA Jam</Title>
    <Genre>Sports</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\phantasy-star-iv.md</ApplicationPath>
    <Developer>Sega</Developer>
    <Notes>Sega Genesis role-playing game fixture.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1993-12-17</ReleaseDate>
    <Title>Phantasy Star IV</Title>
    <Genre>Role-Playing</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Genesis\\shinobi-iii.md</ApplicationPath>
    <Developer>Sega</Developer>
    <Notes>Sega Genesis action game fixture.</Notes>
    <Platform>Sega Genesis</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1993-07-23</ReleaseDate>
    <Title>Shinobi III: Return of the Ninja Master</Title>
    <Genre>Action</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Nintendo Game Boy Advance.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\GBA\\metroid-fusion.gba</ApplicationPath>
    <Developer>Nintendo R&D1</Developer>
    <Notes>GBA side-scrolling Metroid fixture.</Notes>
    <Platform>Nintendo Game Boy Advance</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2002-11-17</ReleaseDate>
    <Title>Metroid Fusion</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GBA\\metroid-zero-mission.gba</ApplicationPath>
    <Developer>Nintendo R&D1</Developer>
    <Notes>GBA remake of the first Metroid fixture.</Notes>
    <Platform>Nintendo Game Boy Advance</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2004-02-09</ReleaseDate>
    <Title>Metroid: Zero Mission</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GBA\\sonic-advance.gba</ApplicationPath>
    <Developer>Dimps</Developer>
    <Notes>GBA Sonic platformer fixture.</Notes>
    <Platform>Nintendo Game Boy Advance</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>2001-12-20</ReleaseDate>
    <Title>Sonic Advance</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GBA\\mario-kart-super-circuit.gba</ApplicationPath>
    <Developer>Intelligent Systems</Developer>
    <Notes>GBA kart racing fixture.</Notes>
    <Platform>Nintendo Game Boy Advance</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2001-07-21</ReleaseDate>
    <Title>Mario Kart: Super Circuit</Title>
    <Genre>Racing</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GBA\\zelda-minish-cap.gba</ApplicationPath>
    <Developer>Capcom</Developer>
    <Notes>GBA Zelda adventure fixture.</Notes>
    <Platform>Nintendo Game Boy Advance</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2004-11-04</ReleaseDate>
    <Title>The Legend of Zelda: The Minish Cap</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\GBA\\advance-wars.gba</ApplicationPath>
    <Developer>Intelligent Systems</Developer>
    <Notes>GBA tactics fixture.</Notes>
    <Platform>Nintendo Game Boy Advance</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>2001-09-10</ReleaseDate>
    <Title>Advance Wars</Title>
    <Genre>Strategy</Genre>
  </Game>
</LaunchBox>`);
  fs.writeFileSync(path.join(platformsDir, 'Super Nintendo Entertainment System.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\SNES\\fallback.sfc</ApplicationPath>
    <Developer>Test Dev</Developer>
    <Notes>Home record with fallback art.</Notes>
    <Platform>Super Nintendo Entertainment System</Platform>
    <Publisher>Test Pub</Publisher>
    <ReleaseDate>1993-01-01</ReleaseDate>
    <Title>Fallback Fighter</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\SNES\\super-mario-world.sfc</ApplicationPath>
    <Developer>Nintendo EAD</Developer>
    <Notes>SNES pack-in platformer fixture.</Notes>
    <Platform>Super Nintendo Entertainment System</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1990-11-21</ReleaseDate>
    <Title>Super Mario World</Title>
    <Genre>Platform</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\SNES\\super-metroid.sfc</ApplicationPath>
    <Developer>Nintendo R&D1</Developer>
    <Notes>SNES exploration action fixture.</Notes>
    <Platform>Super Nintendo Entertainment System</Platform>
    <Publisher>Nintendo</Publisher>
    <ReleaseDate>1994-03-19</ReleaseDate>
    <Title>Super Metroid</Title>
    <Genre>Action-Adventure</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\SNES\\nbajam.sfc</ApplicationPath>
    <Developer>Iguana Entertainment</Developer>
    <Notes>SNES home version of NBA Jam fixture.</Notes>
    <Platform>Super Nintendo Entertainment System</Platform>
    <Publisher>Acclaim</Publisher>
    <ReleaseDate>1994-03-01</ReleaseDate>
    <Title>NBA Jam</Title>
    <Genre>Sports</Genre>
  </Game>
</LaunchBox>`);
};

const makePlaystationXml = () => {
  const platformsDir = path.join(tempRoot, 'LaunchBox', 'Data', 'Platforms');
  fs.mkdirSync(platformsDir, { recursive: true });
  fs.writeFileSync(path.join(platformsDir, 'Sony Playstation.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Sony Playstation\\Xenogears.chd</ApplicationPath>
    <Developer>Square</Developer>
    <Notes>Installed PS1 RPG fixture.</Notes>
    <Platform>Sony Playstation</Platform>
    <Publisher>Square</Publisher>
    <ReleaseDate>1998-10-20</ReleaseDate>
    <Title>Xenogears</Title>
    <Genre>Role-Playing</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Sony Playstation\\Tekken 3.chd</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>Installed PS1 fighting fixture.</Notes>
    <Platform>Sony Playstation</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1998-04-29</ReleaseDate>
    <Title>Tekken 3</Title>
    <Genre>Fighting</Genre>
  </Game>
</LaunchBox>`);
};

const makePlaystation2Xml = () => {
  const platformsDir = path.join(tempRoot, 'LaunchBox', 'Data', 'Platforms');
  fs.mkdirSync(platformsDir, { recursive: true });
  fs.writeFileSync(path.join(platformsDir, 'Sony Playstation 2.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Sony Playstation 2\\God of War.iso</ApplicationPath>
    <Developer>Santa Monica Studio</Developer>
    <Notes>Installed PS2 action fixture.</Notes>
    <Platform>Sony Playstation 2</Platform>
    <Publisher>Sony Computer Entertainment</Publisher>
    <ReleaseDate>2005-03-22</ReleaseDate>
    <Title>God of War</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Sony Playstation 2\\Gran Turismo 3.chd</ApplicationPath>
    <Developer>Polyphony Digital</Developer>
    <Notes>Installed PS2 racing fixture.</Notes>
    <Platform>Sony Playstation 2</Platform>
    <Publisher>Sony Computer Entertainment</Publisher>
    <ReleaseDate>2001-07-10</ReleaseDate>
    <Title>Gran Turismo 3</Title>
    <Genre>Racing</Genre>
  </Game>
</LaunchBox>`);
};

const makePlaystation3Xml = () => {
  const platformsDir = path.join(tempRoot, 'LaunchBox', 'Data', 'Platforms');
  fs.mkdirSync(platformsDir, { recursive: true });
  fs.writeFileSync(path.join(platformsDir, 'Sony Playstation 3.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Sony Playstation 3\\God of War III.iso</ApplicationPath>
    <Developer>Santa Monica Studio</Developer>
    <Notes>Installed PS3 action fixture.</Notes>
    <Platform>Sony Playstation 3</Platform>
    <Publisher>Sony Computer Entertainment</Publisher>
    <ReleaseDate>2010-03-16</ReleaseDate>
    <Title>God of War III</Title>
    <Genre>Action</Genre>
  </Game>
</LaunchBox>`);
};

const makeSonyPspXml = () => {
  const platformsDir = path.join(tempRoot, 'LaunchBox', 'Data', 'Platforms');
  fs.mkdirSync(platformsDir, { recursive: true });
  fs.writeFileSync(path.join(platformsDir, 'Sony PSP.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Sony PSP\\Tekken 6.iso</ApplicationPath>
    <Developer>Bandai Namco Games</Developer>
    <Notes>Installed PSP fighting fixture.</Notes>
    <Platform>Sony PSP</Platform>
    <Publisher>Namco Bandai Games</Publisher>
    <ReleaseDate>2009-11-24</ReleaseDate>
    <Title>Tekken 6</Title>
    <Genre>Fighting</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Sony PSP\\God of War - Ghost of Sparta.iso</ApplicationPath>
    <Developer>Ready at Dawn</Developer>
    <Notes>Installed PSP action fixture.</Notes>
    <Platform>Sony PSP</Platform>
    <Publisher>Sony Computer Entertainment</Publisher>
    <ReleaseDate>2010-11-02</ReleaseDate>
    <Title>God of War: Ghost of Sparta</Title>
    <Genre>Action</Genre>
  </Game>
</LaunchBox>`);
};

beforeAll(async () => {
  originalDriveRoot = process.env.AA_DRIVE_ROOT;
  originalDeweyImageIndexPath = process.env.DEWEY_IMAGE_INDEX_PATH;
  originalDeweyKnowledgeIndexPath = process.env.DEWEY_KNOWLEDGE_INDEX_PATH;
  tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'aa-dewey-media-'));
  process.env.AA_DRIVE_ROOT = tempRoot;
  process.env.DEWEY_IMAGE_INDEX_PATH = path.join(tempRoot, 'backend', 'data', 'dewey_image_index.json');
  process.env.DEWEY_KNOWLEDGE_INDEX_PATH = path.join(tempRoot, 'backend', 'data', 'dewey_knowledge_index.json');

  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Robotron 2084-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Arcade MAME', 'Robotron 2084-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'No Video Game-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Shadow Probe-02.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Pac-Man_ 25th Anniversary Edition-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Ghouls_n Ghosts-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Galaga-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Galaga (USA)-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Rampage-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Run and Gun-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Region Fighter (USA)-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Region Fighter (Japan)-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Street Fighter-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Street Fighter II_ The World Warrior-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Control Panel', 'Street Fighter II_ The World Warrior-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', '1942-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Star Wars-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Screenshot - Gameplay', 'Star Wars-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Star Wars Arcade-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Vs. Super Mario Bros.-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Mario Bros.-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Naomi', 'Screenshot - Gameplay', 'Crazy Taxi-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Naomi', 'crzytaxi.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Crazy Taxi-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Dreamcast', 'Crazy Taxi-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Crazy Taxi.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Sonic Adventure-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Dreamcast', 'Sonic Adventure-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Sonic Adventure.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Soulcalibur-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Dreamcast', 'Soulcalibur-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Soulcalibur.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Jet Set Radio-01.png'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Jet Set Radio.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo GameCube', 'Box - Front', 'Mario Kart_ Double Dash!!-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo GameCube', 'Mario Kart_ Double Dash!!-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo GameCube', 'Mario Kart_ Double Dash!!.pdf'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo GameCube', 'Box - Front', 'Metroid Prime-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo GameCube', 'Video - Snap', 'Metroid Prime-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Bonk_s Adventure-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Bonk_s Adventure-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Bonk_s Adventure.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Blazing Lazers-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Blazing Lazers-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Blazing Lazers.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'R-Type-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'R-Type-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'R-Type.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Splatterhouse-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Splatterhouse-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Splatterhouse.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Galaga _90-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Galaga _90-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Galaga _90.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Devil_s Crush_ Naxat Pinball-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Devil_s Crush_ Naxat Pinball-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Pac-Man-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Pac-Man-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Pac-Man.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Space Invaders-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Space Invaders-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Space Invaders.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Asteroids-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Asteroids-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Asteroids.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Adventure-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Adventure-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Adventure.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Donkey Kong-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Donkey Kong-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Donkey Kong.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Galaga-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Galaga-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Galaga.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Food Fight-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Food Fight-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Food Fight.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Robotron_ 2084-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Robotron_ 2084-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Robotron_ 2084.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Donkey Kong-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Donkey Kong-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Donkey Kong.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Super Huey UH-1X-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Super Huey UH-1X-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'California Games-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'California Games-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'California Games.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Blue Lightning-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Blue Lightning-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'Blue Lightning.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Rampage-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Rampage-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'Rampage.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Klax-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Klax-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'Klax.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Double Dragon-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Double Dragon-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Raiden-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Raiden-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'NFL Football-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'NFL Football-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Super Mario Bros.-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Pac-Man-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Pac-Man-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Pac-Man.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Super Mario Bros. 2-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Super Mario Bros. 3-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Super Mario Bros. 3-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Super Mario Bros. 3.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'The Legend of Zelda-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'The Legend of Zelda-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'The Legend of Zelda.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Stadium Events-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Stadium Events-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Stadium Events.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Little Samson-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Little Samson-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Little Samson.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Panic Restaurant-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Panic Restaurant-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Panic Restaurant.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Cheetahmen II-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Cheetahmen II-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'DuckTales-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'DuckTales-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'DuckTales.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Rollerball-01.png'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Super Mario Bros..pdf'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Box - Front', 'Super Mario Bros. (World)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Box - Front', 'The Legend of Zelda-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Cart - Front', 'Metroid (USA)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Box - Back', 'Legend of Zelda, The (USA) (Rev A)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Disc', 'Final Fantasy VII (USA) (Disc 1)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Box - Front', 'Final Fantasy VII-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Box - Front', 'Metal Gear Solid-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Video - Snap', 'Metal Gear Solid-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Box - Front', 'Castlevania_ Symphony of the Night-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Box - Front', 'Crash Bandicoot-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation', 'Box - Front', 'Ridge Racer-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 2', 'Box - Front', 'Final Fantasy X-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 2', 'Disc', 'Final Fantasy X-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 2', 'Box - Front', 'Metal Gear Solid 2-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 2', 'Disc', 'Metal Gear Solid 2-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 2', 'Video - Snap', 'Metal Gear Solid 2-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Box - Front', 'Batman Arkham Asylum-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Video - Snap', 'Batman Arkham Asylum-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Box - Front', 'God of War III-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Video - Snap', 'God of War III-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Disc', 'God of War III-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Box - Front', 'Grand Theft Auto V-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Video - Snap', 'Grand Theft Auto V-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Box - Front', 'NBA Jam-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Video - Snap', 'NBA Jam-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Disc', 'NBA Jam-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Box - Front', 'Ridge Racer 7-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Video - Snap', 'Ridge Racer 7-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Box - Front', 'Street Fighter IV-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation 3', 'Video - Snap', 'Street Fighter IV-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Box - Front', 'Artwork Only Quest (USA)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Box - Front', 'Super Mario Bros-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U', 'Box - Front', 'Super Mario Bros-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Video - Snap', 'Super Mario Bros. (World)-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Entertainment System', 'Box - Front', 'Donkey Kong (World)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Arcade', 'Arcade - Cabinet', 'Pac-Man-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Arcade', 'Arcade - Cabinet', 'Ms. Pac-Man-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Arcade MAME', 'Arcade - Cabinet', 'Donkey Kong-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Daphne', 'Dragon_s Lair-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'Fallback Fighter-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'Super Mario World-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Super Nintendo Entertainment System', 'Super Mario World-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Super Nintendo Entertainment System', 'Super Mario World.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'Super Metroid-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Super Nintendo Entertainment System', 'Super Metroid-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Super Nintendo Entertainment System', 'Super Metroid.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'NBA Jam-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Super Nintendo Entertainment System', 'NBA Jam-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Super Nintendo Entertainment System', 'NBA Jam.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Sonic the Hedgehog-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Sonic the Hedgehog-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Genesis', 'Sonic the Hedgehog.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Streets of Rage 2-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Streets of Rage 2-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Genesis', 'Streets of Rage 2.pdf'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Genesis', 'Box - Front', 'Streets of Rage 2-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Mortal Kombat-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Mortal Kombat-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'NBA Jam-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'NBA Jam-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Phantasy Star IV-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Phantasy Star IV-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sega Genesis', 'Phantasy Star IV.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Shinobi III_ Return of the Ninja Master-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Shinobi III_ Return of the Ninja Master-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Wii U', 'Box - Front', 'Mario Kart 8-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Wii U', 'Mario Kart 8-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Wii U', 'Box - Front', 'The Legend of Zelda_ Breath of the Wild-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Wii U', 'The Legend of Zelda_ Breath of the Wild-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Genesis', 'Box - Front', 'Golden Axe-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Genesis', 'Box - Front', 'Altered Beast-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Golden Axe-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Altered Beast-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony Playstation', 'Box - Front', 'Xenogears-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sony Playstation', 'Xenogears-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sony Playstation', 'Xenogears.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony Playstation', 'Box - Front', 'Tekken 3-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sony Playstation', 'Tekken 3-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Box - Front', 'God of War-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Disc', 'God of War-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sony Playstation 2', 'God of War-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Sony Playstation 2', 'God of War.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Box - Front', 'Gran Turismo 3-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Disc', 'Gran Turismo 3-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony PSP', 'Box - Front', 'Tekken 6-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sony PSP', 'Tekken 6-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony PSP', 'Box - Front', 'God of War_ Ghost of Sparta-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sony PSP', 'God of War_ Ghost of Sparta-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Sony PSP Minis', 'Box - Front', 'History_ Ice Road Truckers-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Sony PSP Minis', 'History_ Ice Road Truckers-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony PSP', 'Console Photo', 'Sony PSP Console-01.jpg'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation Minis', 'Box - Front', 'History - Ice Road Truckers-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation Minis', 'Video - Snap', 'History - Ice Road Truckers-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sony Playstation Minis', 'Clear Logo', 'History - Ice Road Truckers-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Box - Front', 'Black Pyramid (Bally 1984)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Video - Snap', 'Black Pyramid (Bally 1984)-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Clear Logo', 'Black Pyramid (Bally 1984)-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Video - Snap', 'Bad Cats (Williams 1989)-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Box - Front', 'Bubble Bobble-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Box - Front', 'baldurs gate-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Screenshot - Gameplay', 'baldurs gate-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Clear Logo', 'Baldurs_Gate_Enhanced_Edition-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Screenshot - Gameplay', 'arcanum-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Clear Logo', 'Beneath_A_Steel_Sky-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ScummVM', 'Video - Snap', 'tentacle-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ScummVM', 'Clear Logo', 'samnmax-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ScummVM', 'Box - Front', 'monkey-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ScummVM', 'Video - Snap', 'sky-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Video - Snap', 'A Tale of Vengeance-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Clear Logo', 'A Tale of Vengeance-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Video - Snap', 'Avengers - United Battle Force-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Clear Logo', 'Battle Toads-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Video - Snap', 'X-Men-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', '9 - The Dark Side of Notre Dame-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', 'Abyss - The Wraiths of Eden-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', 'Aloha Solitaire-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', 'Awakening - The Dreamless Castle-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Video - Snap', '10th Frame-01.flv'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Clear Logo', '10th Frame-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Clear Logo', 'Abuse-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Video - Snap', 'Aladdin-01.flv'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Box - Front', 'Ben10-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Screenshot - Gameplay', 'Batman_ Arkham Asylum GOTY Edition-01.jpg'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Screenshot - Game Title', 'Batman_ Arkham Knight-01.jpg'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Clear Logo', 'Akimbot-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Box - Front', 'Devil May Cry 4-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Screenshot - Gameplay', 'GRID-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Video - Snap', 'Abobos Big Adventure-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Screenshot - Game Title', '007-Quantum-of-Solace-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Clear Logo', "Assassin's Creed-01.png"));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Box - Front', 'Blade Arcus from Shining-01.jpg'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Video - Snap', 'BattleFantasia-01.mp4'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Arcade - Cabinet', 'Aliens_ Armageddon-01.png'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Arcade - Marquee', 'Alpine Racer-01.jpg'));
  makeAsset(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Clear Logo', 'Ballistics-01.png'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Metroid Fusion-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Metroid Fusion-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'Metroid Fusion.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Metroid_ Zero Mission-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Metroid_ Zero Mission-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'Metroid_ Zero Mission.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Sonic Advance-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Sonic Advance-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Mario Kart_ Super Circuit-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Mario Kart_ Super Circuit-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'Mario Kart_ Super Circuit.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'The Legend of Zelda_ The Minish Cap-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'The Legend of Zelda_ The Minish Cap-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'The Legend of Zelda_ The Minish Cap.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Advance Wars-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Advance Wars-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Tetris-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Tetris-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Tetris.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Super Mario Land-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Super Mario Land-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Super Mario Land.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Super Mario Land 2_ 6 Golden Coins-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Super Mario Land 2_ 6 Golden Coins-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Super Mario Land 2_ 6 Golden Coins.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'The Legend of Zelda_ Link_s Awakening-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'The Legend of Zelda_ Link_s Awakening-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'The Legend of Zelda_ Link_s Awakening.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Metroid II_ Return of Samus-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Metroid II_ Return of Samus-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Kirby_s Dream Land-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Kirby_s Dream Land-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Donkey Kong-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Donkey Kong-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Donkey Kong.pdf'));
  makeAsset(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Pac-Man-01.png'));
  makeAsset(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Pac-Man-01.mp4'));
  makeAsset(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Pac-Man.pdf'));
  fs.mkdirSync(path.dirname(process.env.DEWEY_IMAGE_INDEX_PATH), { recursive: true });
  const deweyArtworkEntries = [
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Box - Front',
      filename: 'Super Mario Bros. (World)-01.png',
      titleKey: 'super mario bros',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Box - Front',
      filename: 'The Legend of Zelda-01.png',
      titleKey: 'the legend of zelda',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Cart - Front',
      filename: 'Metroid (USA)-01.png',
      titleKey: 'metroid',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Box - Back',
      filename: 'Legend of Zelda, The (USA) (Rev A)-01.png',
      titleKey: 'legend of zelda the usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Disc',
      filename: 'Final Fantasy VII (USA) (Disc 1)-01.png',
      titleKey: 'final fantasy vii usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Box - Front',
      filename: 'Final Fantasy VII-01.png',
      titleKey: 'final fantasy vii',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Box - Front',
      filename: 'Metal Gear Solid-01.png',
      titleKey: 'metal gear solid',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Video - Snap',
      filename: 'Metal Gear Solid-01.mp4',
      titleKey: 'metal gear solid',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Box - Front',
      filename: 'Castlevania_ Symphony of the Night-01.png',
      titleKey: 'castlevania symphony of the night',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Box - Front',
      filename: 'Crash Bandicoot-01.png',
      titleKey: 'crash bandicoot',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Box - Front',
      filename: 'Ridge Racer-01.png',
      titleKey: 'ridge racer',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 2',
      imageType: 'Box - Front',
      filename: 'Final Fantasy X-01.png',
      titleKey: 'final fantasy x',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 2',
      imageType: 'Disc',
      filename: 'Final Fantasy X-01.png',
      titleKey: 'final fantasy x',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 2',
      imageType: 'Box - Front',
      filename: 'Metal Gear Solid 2-01.png',
      titleKey: 'metal gear solid 2',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 2',
      imageType: 'Disc',
      filename: 'Metal Gear Solid 2-01.png',
      titleKey: 'metal gear solid 2',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 2',
      imageType: 'Video - Snap',
      filename: 'Metal Gear Solid 2-01.mp4',
      titleKey: 'metal gear solid 2',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Box - Front',
      filename: 'Batman Arkham Asylum-01.png',
      titleKey: 'batman arkham asylum',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Video - Snap',
      filename: 'Batman Arkham Asylum-01.mp4',
      titleKey: 'batman arkham asylum',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Box - Front',
      filename: 'God of War III-01.png',
      titleKey: 'god of war iii',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Video - Snap',
      filename: 'God of War III-01.mp4',
      titleKey: 'god of war iii',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Disc',
      filename: 'God of War III-01.png',
      titleKey: 'god of war iii',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Box - Front',
      filename: 'Grand Theft Auto V-01.png',
      titleKey: 'grand theft auto v',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Video - Snap',
      filename: 'Grand Theft Auto V-01.mp4',
      titleKey: 'grand theft auto v',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Box - Front',
      filename: 'NBA Jam-01.png',
      titleKey: 'nba jam',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Video - Snap',
      filename: 'NBA Jam-01.mp4',
      titleKey: 'nba jam',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Disc',
      filename: 'NBA Jam-01.png',
      titleKey: 'nba jam',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Box - Front',
      filename: 'Ridge Racer 7-01.png',
      titleKey: 'ridge racer 7',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Video - Snap',
      filename: 'Ridge Racer 7-01.mp4',
      titleKey: 'ridge racer 7',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Box - Front',
      filename: 'Street Fighter IV-01.png',
      titleKey: 'street fighter iv',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation 3',
      imageType: 'Video - Snap',
      filename: 'Street Fighter IV-01.mp4',
      titleKey: 'street fighter iv',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony PSP',
      imageType: 'Console Photo',
      filename: 'Sony PSP Console-01.jpg',
      titleKey: 'sony psp console',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation Minis',
      imageType: 'Box - Front',
      filename: 'History - Ice Road Truckers-01.png',
      titleKey: 'history ice road truckers',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation Minis',
      imageType: 'Video - Snap',
      filename: 'History - Ice Road Truckers-01.mp4',
      titleKey: 'history ice road truckers',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation Minis',
      imageType: 'Clear Logo',
      filename: 'History - Ice Road Truckers-01.png',
      titleKey: 'history ice road truckers',
    }),
    makeDeweyArtworkEntry({
      platform: 'Future Pinball',
      imageType: 'Box - Front',
      filename: 'Black Pyramid (Bally 1984)-01.png',
      titleKey: 'black pyramid',
    }),
    makeDeweyArtworkEntry({
      platform: 'Future Pinball',
      imageType: 'Video - Snap',
      filename: 'Black Pyramid (Bally 1984)-01.mp4',
      titleKey: 'black pyramid',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Future Pinball',
      imageType: 'Clear Logo',
      filename: 'Black Pyramid (Bally 1984)-01.png',
      titleKey: 'black pyramid',
    }),
    makeDeweyArtworkEntry({
      platform: 'Future Pinball',
      imageType: 'Video - Snap',
      filename: 'Bad Cats (Williams 1989)-01.mp4',
      titleKey: 'bad cats',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Future Pinball',
      imageType: 'Box - Front',
      filename: 'Bubble Bobble-01.png',
      titleKey: 'bubble bobble',
    }),
    makeDeweyArtworkEntry({
      platform: 'GOG.com',
      imageType: 'Box - Front',
      filename: 'baldurs gate-01.png',
      titleKey: 'baldurs gate',
    }),
    makeDeweyArtworkEntry({
      platform: 'GOG.com',
      imageType: 'Screenshot - Gameplay',
      filename: 'baldurs gate-01.png',
      titleKey: 'baldurs gate',
    }),
    makeDeweyArtworkEntry({
      platform: 'GOG.com',
      imageType: 'Clear Logo',
      filename: 'Baldurs_Gate_Enhanced_Edition-01.png',
      titleKey: 'baldurs gate',
    }),
    makeDeweyArtworkEntry({
      platform: 'GOG.com',
      imageType: 'Screenshot - Gameplay',
      filename: 'arcanum-01.png',
      titleKey: 'arcanum',
    }),
    makeDeweyArtworkEntry({
      platform: 'GOG.com',
      imageType: 'Clear Logo',
      filename: 'Beneath_A_Steel_Sky-01.png',
      titleKey: 'beneath a steel sky',
    }),
    makeDeweyArtworkEntry({
      platform: 'ScummVM',
      imageType: 'Video - Snap',
      filename: 'tentacle-01.mp4',
      titleKey: 'tentacle',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'ScummVM',
      imageType: 'Clear Logo',
      filename: 'samnmax-01.png',
      titleKey: 'samnmax',
    }),
    makeDeweyArtworkEntry({
      platform: 'ScummVM',
      imageType: 'Box - Front',
      filename: 'monkey-01.png',
      titleKey: 'monkey',
    }),
    makeDeweyArtworkEntry({
      platform: 'ScummVM',
      imageType: 'Video - Snap',
      filename: 'sky-01.mp4',
      titleKey: 'sky',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'OpenBOR',
      imageType: 'Video - Snap',
      filename: 'A Tale of Vengeance-01.mp4',
      titleKey: 'a tale of vengeance',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'OpenBOR',
      imageType: 'Clear Logo',
      filename: 'A Tale of Vengeance-01.png',
      titleKey: 'a tale of vengeance',
    }),
    makeDeweyArtworkEntry({
      platform: 'OpenBOR',
      imageType: 'Video - Snap',
      filename: 'Avengers - United Battle Force-01.mp4',
      titleKey: 'avengers united battle force',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'OpenBOR',
      imageType: 'Clear Logo',
      filename: 'Battle Toads-01.png',
      titleKey: 'battle toads',
    }),
    makeDeweyArtworkEntry({
      platform: 'OpenBOR',
      imageType: 'Video - Snap',
      filename: 'X-Men-01.mp4',
      titleKey: 'x men',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Big Fish Games',
      imageType: 'Clear Logo',
      filename: '9 - The Dark Side of Notre Dame-01.png',
      titleKey: '9 the dark side of notre dame',
    }),
    makeDeweyArtworkEntry({
      platform: 'Big Fish Games',
      imageType: 'Clear Logo',
      filename: 'Abyss - The Wraiths of Eden-01.png',
      titleKey: 'abyss the wraiths of eden',
    }),
    makeDeweyArtworkEntry({
      platform: 'Big Fish Games',
      imageType: 'Clear Logo',
      filename: 'Aloha Solitaire-01.png',
      titleKey: 'aloha solitaire',
    }),
    makeDeweyArtworkEntry({
      platform: 'Big Fish Games',
      imageType: 'Clear Logo',
      filename: 'Awakening - The Dreamless Castle-01.png',
      titleKey: 'awakening the dreamless castle',
    }),
    makeDeweyArtworkEntry({
      platform: 'DOS Box',
      imageType: 'Video - Snap',
      filename: '10th Frame-01.flv',
      titleKey: '10th frame',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'DOS Box',
      imageType: 'Clear Logo',
      filename: '10th Frame-01.png',
      titleKey: '10th frame',
    }),
    makeDeweyArtworkEntry({
      platform: 'DOS Box',
      imageType: 'Clear Logo',
      filename: 'Abuse-01.png',
      titleKey: 'abuse',
    }),
    makeDeweyArtworkEntry({
      platform: 'DOS Box',
      imageType: 'Video - Snap',
      filename: 'Aladdin-01.flv',
      titleKey: 'aladdin',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Windows',
      imageType: 'Box - Front',
      filename: 'Ben10-01.png',
      titleKey: 'ben10',
    }),
    makeDeweyArtworkEntry({
      platform: 'Windows',
      imageType: 'Screenshot - Gameplay',
      filename: 'Batman_ Arkham Asylum GOTY Edition-01.jpg',
      titleKey: 'batman arkham asylum goty edition',
    }),
    makeDeweyArtworkEntry({
      platform: 'Windows',
      imageType: 'Screenshot - Game Title',
      filename: 'Batman_ Arkham Knight-01.jpg',
      titleKey: 'batman arkham knight',
    }),
    makeDeweyArtworkEntry({
      platform: 'Windows',
      imageType: 'Clear Logo',
      filename: 'Akimbot-01.png',
      titleKey: 'akimbot',
    }),
    makeDeweyArtworkEntry({
      platform: 'PC GAMES',
      imageType: 'Box - Front',
      filename: 'Devil May Cry 4-01.png',
      titleKey: 'devil may cry 4',
    }),
    makeDeweyArtworkEntry({
      platform: 'PC GAMES',
      imageType: 'Screenshot - Gameplay',
      filename: 'GRID-01.png',
      titleKey: 'grid',
    }),
    makeDeweyArtworkEntry({
      platform: 'PC GAMES',
      imageType: 'Video - Snap',
      filename: 'Abobos Big Adventure-01.mp4',
      titleKey: 'abobos big adventure',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'PC GAMES',
      imageType: 'Screenshot - Game Title',
      filename: '007-Quantum-of-Solace-01.png',
      titleKey: '007 quantum of solace',
    }),
    makeDeweyArtworkEntry({
      platform: 'PC GAMES',
      imageType: 'Clear Logo',
      filename: "Assassin's Creed-01.png",
      titleKey: 'assassins creed',
    }),
    makeDeweyArtworkEntry({
      platform: 'teknoparrot',
      imageType: 'Box - Front',
      filename: 'Blade Arcus from Shining-01.jpg',
      titleKey: 'blade arcus from shining',
    }),
    makeDeweyArtworkEntry({
      platform: 'teknoparrot',
      imageType: 'Video - Snap',
      filename: 'BattleFantasia-01.mp4',
      titleKey: 'battle fantasia',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'teknoparrot',
      imageType: 'Arcade - Cabinet',
      filename: 'Aliens_ Armageddon-01.png',
      titleKey: 'aliens armageddon',
    }),
    makeDeweyArtworkEntry({
      platform: 'teknoparrot',
      imageType: 'Arcade - Marquee',
      filename: 'Alpine Racer-01.jpg',
      titleKey: 'alpine racer',
    }),
    makeDeweyArtworkEntry({
      platform: 'teknoparrot',
      imageType: 'Clear Logo',
      filename: 'Ballistics-01.png',
      titleKey: 'ballistics',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo GameCube',
      imageType: 'Box - Front',
      filename: 'Metroid Prime-01.png',
      titleKey: 'metroid prime',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo GameCube',
      imageType: 'Video - Snap',
      filename: 'Metroid Prime-01.mp4',
      titleKey: 'metroid prime',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Box - Front',
      filename: 'Artwork Only Quest (USA)-01.png',
      titleKey: 'artwork only quest',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Box - Front',
      filename: 'Super Mario Bros-01.png',
      titleKey: 'super mario bros',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U',
      imageType: 'Box - Front',
      filename: 'Super Mario Bros-01.png',
      titleKey: 'super mario bros',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Video - Snap',
      filename: 'Super Mario Bros. (World)-01.mp4',
      titleKey: 'super mario bros',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Box - Front',
      filename: 'Donkey Kong (World)-01.png',
      titleKey: 'donkey kong',
    }),
    makeDeweyArtworkEntry({
      platform: 'Arcade',
      imageType: 'Arcade - Cabinet',
      filename: 'Pac-Man-01.png',
      titleKey: 'pac man',
    }),
    makeDeweyArtworkEntry({
      platform: 'Arcade',
      imageType: 'Arcade - Cabinet',
      filename: 'Ms. Pac-Man-01.png',
      titleKey: 'ms pac man',
    }),
    makeDeweyArtworkEntry({
      platform: 'Arcade MAME',
      imageType: 'Arcade - Cabinet',
      filename: 'Donkey Kong-01.png',
      titleKey: 'donkey kong',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Genesis',
      imageType: 'Box - Front',
      filename: 'Golden Axe-01.png',
      titleKey: 'golden axe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Genesis',
      imageType: 'Box - Front',
      filename: 'Streets of Rage 2-01.png',
      titleKey: 'streets of rage 2',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Genesis',
      imageType: 'Box - Front',
      filename: 'Altered Beast-01.png',
      titleKey: 'altered beast',
    }),
  ];
  fs.writeFileSync(process.env.DEWEY_IMAGE_INDEX_PATH, JSON.stringify({
    manifest: {
      version: 4,
      built_at: new Date().toISOString(),
      normalization_dialect: 'dewey-launchbox-media-v3',
      entry_count: deweyArtworkEntries.length + 1,
    },
    entries: [...deweyArtworkEntries, {
      platform: 'Arcade MAME',
      image_type: 'Screenshot - Gameplay',
      image_type_key: 'screenshot gameplay',
      region: '',
      filename: 'Shadow Probe-01.png',
      game_title: 'Shadow Probe',
      title_key: 'shadow probe',
      relative_path: 'LaunchBox/Images/Arcade MAME/Screenshot - Gameplay/Shadow Probe-01.png',
      source_tree: 'launchbox_images',
    }],
  }), 'utf-8');
  fs.mkdirSync(path.dirname(process.env.DEWEY_KNOWLEDGE_INDEX_PATH), { recursive: true });
  fs.writeFileSync(process.env.DEWEY_KNOWLEDGE_INDEX_PATH, JSON.stringify({
    schemaVersion: 1,
    games: [
      knowledgeGame({
        title: 'Final Fantasy VII',
        releaseYear: '1997',
        genre: 'Role-Playing',
        notes: 'Dewey KB fixture for a PS1 role-playing game with disc artwork.',
        imageTypes: ['Box - Front', 'Disc'],
      }),
      knowledgeGame({
        title: 'Metal Gear Solid',
        releaseYear: '1998',
        genre: 'Action',
        notes: 'Dewey KB fixture for a PS1 stealth action game.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation/Video - Snap/Metal Gear Solid-01.mp4'],
      }),
      knowledgeGame({
        title: 'Castlevania: Symphony of the Night',
        releaseYear: '1997',
        genre: 'Action / Adventure',
      }),
      knowledgeGame({ title: 'Crash Bandicoot', releaseYear: '1996', genre: 'Platform' }),
      knowledgeGame({ title: 'Ridge Racer', releaseYear: '1995', genre: 'Racing' }),
      knowledgeGame({ title: 'Xenogears', releaseYear: '1998', genre: 'Role-Playing' }),
      knowledgeGame({ title: 'Tekken 3', releaseYear: '1998', genre: 'Fighting' }),
      knowledgeGame({
        title: 'Final Fantasy X',
        platform: 'Sony Playstation 2',
        releaseYear: '2001',
        genre: 'Role-Playing',
        notes: 'Dewey KB fixture for a PS2 role-playing game with disc artwork and no local video.',
        imageTypes: ['Box - Front', 'Disc'],
      }),
      knowledgeGame({
        title: 'Metal Gear Solid 2',
        platform: 'Sony Playstation 2',
        releaseYear: '2001',
        genre: 'Action',
        notes: 'Dewey KB fixture for a PS2 stealth action game with sparse video coverage.',
        imageTypes: ['Box - Front', 'Disc'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 2/Video - Snap/Metal Gear Solid 2-01.mp4'],
      }),
      knowledgeGame({ title: 'God of War', platform: 'Sony Playstation 2', releaseYear: '2005', genre: 'Action' }),
      knowledgeGame({ title: 'Gran Turismo 3', platform: 'Sony Playstation 2', releaseYear: '2001', genre: 'Racing' }),
      knowledgeGame({
        title: 'Batman: Arkham Asylum',
        platform: 'Sony Playstation 3',
        releaseYear: '2009',
        genre: 'Action',
        notes: 'Dewey KB fixture for a PS3 action game with local artwork and video.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/Batman Arkham Asylum-01.mp4'],
      }),
      knowledgeGame({
        title: 'God of War III',
        platform: 'Sony Playstation 3',
        releaseYear: '2010',
        genre: 'Action',
        notes: 'Dewey KB fixture for an installed PS3 action game with local disc art.',
        imageTypes: ['Box - Front', 'Disc'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/God of War III-01.mp4'],
      }),
      knowledgeGame({
        title: 'Grand Theft Auto V',
        platform: 'Sony Playstation 3',
        releaseYear: '2013',
        genre: 'Action',
        notes: 'Dewey KB fixture for a PS3 open-world game with local artwork and video.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/Grand Theft Auto V-01.mp4'],
      }),
      knowledgeGame({
        title: 'NBA Jam',
        platform: 'Sony Playstation 3',
        releaseYear: '2010',
        genre: 'Sports',
        imageTypes: ['Box - Front', 'Disc'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/NBA Jam-01.mp4'],
      }),
      knowledgeGame({
        title: 'Ridge Racer 7',
        platform: 'Sony Playstation 3',
        releaseYear: '2006',
        genre: 'Racing',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/Ridge Racer 7-01.mp4'],
      }),
      knowledgeGame({
        title: 'Tekken 6',
        platform: 'Sony PSP',
        releaseYear: '2009',
        genre: 'Fighting',
        notes: 'Dewey KB fixture for an installed PSP fighting game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'God of War: Ghost of Sparta',
        platform: 'Sony PSP',
        releaseYear: '2010',
        genre: 'Action',
        notes: 'Dewey KB fixture for an installed PlayStation Portable action game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'History: Ice Road Truckers',
        platform: 'Sony PSP Minis',
        releaseYear: '2011',
        genre: 'Racing',
        notes: 'Dewey KB fixture for an installed PSP Minis game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'Mario Kart 8',
        platform: 'Nintendo Wii U',
        releaseYear: '2014',
        genre: 'Racing',
        notes: 'Dewey KB fixture for an installed Wii U game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'The Legend of Zelda: Breath of the Wild',
        platform: 'Nintendo Wii U',
        releaseYear: '2017',
        genre: 'Action / Adventure',
        notes: 'Dewey KB fixture for an installed Wii U adventure game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'Metroid Prime',
        platform: 'Nintendo GameCube',
        releaseYear: '2002',
        genre: 'Action / Adventure',
        notes: 'Dewey KB fixture for a GameCube first-person adventure with local Dewey artwork.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Nintendo GameCube/Video - Snap/Metroid Prime-01.mp4'],
      }),
    ],
  }), 'utf-8');
  makePlatformXml();
  makePlaystationXml();
  makePlaystation2Xml();
  makePlaystation3Xml();
  makeSonyPspXml();

  ({
    resolvePreferredMedia,
    resolveAllArcadeMedia,
    scanTextForArcadeTitles,
    buildConsoleMediaBundle,
    initIndex,
    extractSubjectMatch,
    extractDeweyArtworkSubjectMatch,
    getPlatformAmbiguityForSubject,
    getPreferredPlatformsFromQuery,
  } = await import(`../services/launchboxIndex.js?deweyMedia=${Date.now()}`));
  await initIndex({ preferBackendSnapshot: false });
});

afterAll(() => {
  if (originalDriveRoot === undefined) delete process.env.AA_DRIVE_ROOT;
  else process.env.AA_DRIVE_ROOT = originalDriveRoot;
  if (originalDeweyImageIndexPath === undefined) delete process.env.DEWEY_IMAGE_INDEX_PATH;
  else process.env.DEWEY_IMAGE_INDEX_PATH = originalDeweyImageIndexPath;
  if (originalDeweyKnowledgeIndexPath === undefined) delete process.env.DEWEY_KNOWLEDGE_INDEX_PATH;
  else process.env.DEWEY_KNOWLEDGE_INDEX_PATH = originalDeweyKnowledgeIndexPath;
  if (tempRoot) fs.rmSync(tempRoot, { recursive: true, force: true });
});

describe('Dewey LaunchBox media resolver gameplay intent', () => {
  it('prefers a local video snap for plain gameplay requests', () => {
    const result = resolvePreferredMedia(game('Robotron 2084'), 'show me gameplay for Robotron 2084');

    expect(result.primaryMedia).toMatchObject({
      kind: 'video',
      type: 'Gameplay Video',
      folder: 'LaunchBox Video Snap',
    });
    expect(result.primaryMedia.url).toContain('/api/launchbox/video/');
    expect(result.primaryMedia.poster).toContain('/api/launchbox/image/');
    expect(result.requestedMediaFound).toBe(true);
    expect(result.requestedMediaType).toBe('Gameplay Video');
  });

  it('keeps explicit gameplay screenshot requests on screenshots', () => {
    const result = resolvePreferredMedia(game('Robotron 2084'), 'show me a gameplay screenshot for Robotron 2084');

    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
    });
    expect(result.primaryMedia.url).toContain('/api/launchbox/image/');
  });

  it('labels a gameplay screenshot as an alternate when no local video snap exists', () => {
    const result = resolvePreferredMedia(game('No Video Game'), 'show me gameplay for No Video Game');

    expect(result.video).toBeNull();
    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
    });
    expect(result.requestedMediaFound).toBe(false);
    expect(result.requestedMediaType).toBe('Gameplay Video');
  });

  it('prefers the original arcade game for a generic Pac-Man gameplay request', () => {
    const result = extractSubjectMatch('show me gameplay of Pac-Man');

    expect(result.game.title).toBe('Pac Man');
    expect(result.matchStrategy).not.toBe('none');
  });

  it('does not let Ms. Pac-Man steal bare Pac-Man media requests', () => {
    const result = extractSubjectMatch('show me the Pac-Man video game');
    const compareResult = extractSubjectMatch('what is the difference between Pac-Man and Ms. Pac-Man?');
    const msResult = extractSubjectMatch('show me gameplay for Ms. Pac-Man');
    const msPackmanResult = extractSubjectMatch('show me a Ms. Packman arcade cabinet');

    expect(result.game.title).toBe('Pac Man');
    expect(compareResult.game.title).toBe('Pac Man');
    expect(msResult.game.title).toBe('Ms. Pac-Man');
    expect(msPackmanResult.game.title).toBe('Ms. Pac-Man');
    expect(msPackmanResult.matchStrategy).not.toBe('none');
  });

  it('treats Sega Naomi as an arcade cabinet platform for Crazy Taxi', () => {
    const result = extractSubjectMatch('show me the Crazy Taxi arcade cabinet');

    expect(result.game).toMatchObject({
      title: 'Crazy Taxi',
      platform: 'Sega Naomi',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);

    const gallery = resolveAllArcadeMedia('show me the Crazy Taxi arcade cabinet');
    expect(gallery.found).toBe(true);
    expect(gallery.game).toMatchObject({
      title: 'Crazy Taxi',
      platform: 'Sega Naomi',
    });
    expect(gallery.media.map(item => item.kind)).toContain('video');
    expect(gallery.media.find(item => item.kind === 'video')?.url).toContain('crzytaxi.mp4');
    expect(gallery.diagnostic).toMatchObject({
      reason: 'arcade_media_gallery',
      matchType: 'exact',
    });
  });

  it('still honors an explicit expanded Pac-Man variant title', () => {
    const result = extractSubjectMatch('show me gameplay of Pac-Man: 25th Anniversary Edition');

    expect(result.game.title).toBe('Pac-Man: 25th Anniversary Edition');
    expect(result.matchStrategy).not.toBe('none');
  });

  it('does not treat generic history wording as a generated colon-prefix title alias', () => {
    const result = extractSubjectMatch("I'm looking for some history on an arcade cabinet");
    const bareHistory = extractSubjectMatch('history');
    const explicitTitle = extractSubjectMatch('show me History: Ice Road Truckers');

    expect(result.game).toBeNull();
    expect(result.matchStrategy).toBe('none');
    expect(bareHistory.game).toBeNull();
    expect(bareHistory.matchStrategy).toBe('none');
    expect(explicitTitle.game).toMatchObject({
      title: 'History: Ice Road Truckers',
      platform: 'Sony PSP Minis',
    });
  });

  it('extracts a concrete title from discussion wording', () => {
    const result = extractSubjectMatch("We're having a discussion about RoboCharm.");
    const missing = extractSubjectMatch("We're having a discussion about Missing RoboCharm.");

    expect(result).toMatchObject({
      matchStrategy: 'discussion_subject_exact',
      matchedTitle: 'robocharm',
      originalRequestedTitle: 'RoboCharm',
    });
    expect(result.game).toMatchObject({
      title: 'RoboCharm',
      platform: 'Arcade MAME',
    });
    expect(missing).toMatchObject({
      game: null,
      matchStrategy: 'discussion_subject_miss',
      matchedTitle: 'missing robocharm',
      originalRequestedTitle: 'Missing RoboCharm',
    });
  });

  it('resolves Arabic sequel suffixes without collapsing Street Fighter 2 into base Street Fighter', () => {
    const result = extractSubjectMatch('show me the Street Fighter 2 cabinet');

    expect(result.game.title).toBe('Street Fighter II: The World Warrior');
    expect(result.game.platform).toBe('Arcade MAME');
    expect(result.matchedTitle).toBe('street fighter 2');

    const media = resolvePreferredMedia(result.game, 'show me the Street Fighter 2 cabinet');
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(media.primaryMedia.url).toContain('Street%20Fighter%20II_%20The%20World%20Warrior-01.png');
  });

  it('prefers arcade sequel media over an exact home-port title for cabinet asks', () => {
    const result = extractSubjectMatch('show me the Street Fighter II cabinet');

    expect(result.game.title).toBe('Street Fighter II: The World Warrior');
    expect(result.game.platform).toBe('Arcade MAME');

    const media = resolvePreferredMedia(result.game, 'show me the Street Fighter II cabinet');
    expect(media.requestedMediaFound).toBe(true);
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
  });

  it('resolves follow-up control panel intent for the Street Fighter II arcade record', () => {
    const result = extractSubjectMatch('show me the Street Fighter II control panel');

    expect(result.game.title).toBe('Street Fighter II: The World Warrior');
    const media = resolvePreferredMedia(result.game, 'show me the Street Fighter II control panel');
    expect(media.requestedMediaFound).toBe(true);
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Control Panel',
      platform: 'Arcade MAME',
    });
  });

  it('treats arcade panel as control panel without stealing side panel cabinet requests', () => {
    const arcadePanelResult = extractSubjectMatch('show me the arcade panel for Street Fighter II');
    const arcadePanelMedia = resolvePreferredMedia(
      arcadePanelResult.game,
      'show me the arcade panel for Street Fighter II',
    );

    expect(arcadePanelMedia.requestedMediaFound).toBe(true);
    expect(arcadePanelMedia.requestedMediaType).toBe('Arcade - Control Panel');
    expect(arcadePanelMedia.primaryMedia).toMatchObject({
      folder: 'Arcade - Control Panel',
      platform: 'Arcade MAME',
    });

    const sidePanelMedia = resolvePreferredMedia(
      arcadePanelResult.game,
      'show me the side panel for Street Fighter II',
    );
    expect(sidePanelMedia.requestedMediaType).toBe('Arcade - Cabinet');
  });

  it('keeps standalone numbered titles literal when adding suffix aliases', () => {
    const result = extractSubjectMatch('show me gameplay of 1942');

    expect(result.game.title).toBe('1942');
    expect(result.game.platform).toBe('Arcade MAME');
  });

  it('keeps plain Star Wars Arcade cabinet wording on the 1993 Sega record', () => {
    const result = extractSubjectMatch('show me a Star Wars arcade cabinet');

    expect(result.game).toMatchObject({
      title: 'Star Wars Arcade',
      platform: 'Arcade MAME',
    });

    const media = resolvePreferredMedia(result.game, 'show me a Star Wars arcade cabinet');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(media.primaryMedia.url).toContain('Star%20Wars%20Arcade-01.png');
  });

  it('prefers the 1983 vector Star Wars record for first/original arcade wording', () => {
    const result = extractSubjectMatch('Awesome. Show me the first Star Wars arcade cabinet.');

    expect(result.matchStrategy).toBe('star_wars_original_arcade_hint');
    expect(result.game).toMatchObject({
      title: 'Star Wars',
      platform: 'Arcade MAME',
      publisher: 'Atari',
    });

    const media = resolvePreferredMedia(result.game, 'Awesome. Show me the first Star Wars arcade cabinet.');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(media.primaryMedia.url).toContain('Star%20Wars-01.png');
    expect(media.primaryMedia.url).not.toContain('Star%20Wars%20Arcade');
  });

  it('treats need-to-see vector Star Wars wording as a cabinet request for the 1983 record', () => {
    const result = extractSubjectMatch('I need to see the Vector Star Wars arcade');

    expect(result.matchStrategy).toBe('star_wars_original_arcade_hint');
    expect(result.game).toMatchObject({
      title: 'Star Wars',
      platform: 'Arcade MAME',
    });

    const media = resolvePreferredMedia(result.game, 'I need to see the Vector Star Wars arcade');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(media.primaryMedia.url).toContain('Star%20Wars-01.png');
  });

  it('defaults bare Super Mario Bros media asks to the 1985 NES title', () => {
    const result = extractSubjectMatch('show me Super Mario Bros');
    const ambiguity = getPlatformAmbiguityForSubject('show me Super Mario Bros', result);
    const exactTitle = extractSubjectMatch('Super Mario Bros.');
    const exactTitleAmbiguity = getPlatformAmbiguityForSubject('Super Mario Bros.', exactTitle);

    expect(ambiguity.needsClarification).toBe(false);
    expect(exactTitleAmbiguity.needsClarification).toBe(false);
    expect(result.game).toMatchObject({
      title: 'Super Mario Bros.',
      platform: 'Nintendo Entertainment System',
    });

    const media = resolvePreferredMedia(result.game, 'show me Super Mario Bros box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
      sourceTree: 'dewey_artwork',
    });
    expect(media.primaryMedia.url).toContain('Super%20Mario%20Bros.%20(World)-01.png');
  });

  it('acts directly on definitive Super Mario Bros arcade cabinet wording', () => {
    const result = extractSubjectMatch('show me the Super Mario Bros arcade cabinet');
    const ambiguity = getPlatformAmbiguityForSubject('show me the Super Mario Bros arcade cabinet', result);

    expect(ambiguity.needsClarification).toBe(false);
    expect(result.game).toMatchObject({
      title: 'Vs. Super Mario Bros.',
      platform: 'Arcade MAME',
    });

    const media = resolvePreferredMedia(result.game, 'show me the Super Mario Bros arcade cabinet');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
  });

  it('acts directly on definitive NES Super Mario Bros box art wording', () => {
    const result = extractSubjectMatch('show me NES Super Mario Bros box art');
    const ambiguity = getPlatformAmbiguityForSubject('show me NES Super Mario Bros box art', result);

    expect(ambiguity.needsClarification).toBe(false);
    expect(result.game).toMatchObject({
      title: 'Super Mario Bros.',
      platform: 'Nintendo Entertainment System',
    });

    const media = resolvePreferredMedia(result.game, 'show me NES Super Mario Bros box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
      sourceTree: 'dewey_artwork',
    });
    expect(media.primaryMedia.url).toContain('Super%20Mario%20Bros.%20(World)-01.png');
  });

  it('defaults bare Mario Bros media asks to the earlier arcade title', () => {
    const result = extractSubjectMatch('show me Mario Bros');
    const ambiguity = getPlatformAmbiguityForSubject('show me Mario Bros', result);

    expect(ambiguity.needsClarification).toBe(false);
    expect(result.game).toMatchObject({
      title: 'Mario Bros.',
      platform: 'Arcade MAME',
    });

    const media = resolvePreferredMedia(result.game, 'show me Mario Bros cabinet');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(media.primaryMedia.url).toContain('Mario%20Bros.-01.png');
  });

  it('maps console cartridge wording to Dewey artwork Cart - Front media', () => {
    const media = resolvePreferredMedia(
      consoleGame('Metroid', 'Nintendo Entertainment System'),
      'show me the cartridge for Metroid on NES',
    );

    expect(media.requestedMediaFound).toBe(true);
    expect(media.requestedMediaType).toBe('Cart - Front');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Cart - Front',
      platform: 'Nintendo Entertainment System',
      sourceTree: 'dewey_artwork',
    });
    expect(media.primaryMedia.url).toContain('Metroid%20(USA)-01.png');
  });

  it('maps console back cover wording to Dewey artwork Box - Back media', () => {
    const media = resolvePreferredMedia(
      consoleGame('The Legend of Zelda', 'Nintendo Entertainment System'),
      'show me the back cover for Zelda NES',
    );

    expect(media.requestedMediaFound).toBe(true);
    expect(media.requestedMediaType).toBe('Box - Back');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Back',
      platform: 'Nintendo Entertainment System',
      sourceTree: 'dewey_artwork',
    });
    expect(media.primaryMedia.url).toContain('Legend%20of%20Zelda%2C%20The%20(USA)%20(Rev%20A)-01.png');
  });

  it('maps disc wording to Dewey artwork Disc media for PlayStation titles', () => {
    const media = resolvePreferredMedia(
      consoleGame('Final Fantasy VII', 'Sony Playstation'),
      'show me the disc for Final Fantasy VII on PlayStation',
    );

    expect(media.requestedMediaFound).toBe(true);
    expect(media.requestedMediaType).toBe('Disc');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Disc',
      platform: 'Sony Playstation',
      sourceTree: 'dewey_artwork',
    });
    expect(media.primaryMedia.url).toContain('Final%20Fantasy%20VII%20(USA)%20(Disc%201)-01.png');
  });

  it('uses Dewey KB metadata for PlayStation artwork-only titles outside the installed LaunchBox subset', () => {
    const result = extractDeweyArtworkSubjectMatch('Tell me about Metal Gear Solid on PlayStation');

    expect(result.matchStrategy).toBe('dewey_artwork_media_only');
    expect(result.game).toMatchObject({
      title: 'Metal Gear Solid',
      platform: 'Sony Playstation',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(result.game.notes).toContain('PS1 stealth action');

    const media = resolvePreferredMedia(result.game, 'Tell me about Metal Gear Solid on PlayStation');
    const bundle = buildConsoleMediaBundle(result.game, 'Tell me about Metal Gear Solid on PlayStation', {
      images: media.images,
      video: media.video,
    });

    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation',
      sourceTree: 'dewey_artwork',
    });
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toContain('video');
    expect(bundle.manualStatus).toBe('missing');
  });

  it('keeps installed PlayStation titles playable while carrying the console media bundle', () => {
    const result = extractSubjectMatch('Xenogears PS1');
    const media = resolvePreferredMedia(result.game, 'Xenogears PS1');
    const bundle = buildConsoleMediaBundle(result.game, 'Xenogears PS1', {
      images: media.images,
      video: media.video,
    });

    expect(result.game).toMatchObject({
      title: 'Xenogears',
      platform: 'Sony Playstation',
      playableMetadata: true,
      knowledgeMetadata: true,
    });
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(bundle.manualStatus).toBe('found');
  });

  it('uses Dewey KB metadata for PlayStation 2 artwork-only titles without marking them playable', () => {
    const result = extractDeweyArtworkSubjectMatch('Tell me about Final Fantasy X on PS2');

    expect(result.matchStrategy).toBe('dewey_artwork_media_only');
    expect(result.game).toMatchObject({
      title: 'Final Fantasy X',
      platform: 'Sony Playstation 2',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });

    const media = resolvePreferredMedia(result.game, 'Tell me about Final Fantasy X on PS2');
    const bundle = buildConsoleMediaBundle(result.game, 'Tell me about Final Fantasy X on PS2', {
      images: media.images,
      video: media.video,
    });

    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
      sourceTree: 'dewey_artwork',
    });
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
    });
    expect(bundle.contextMedia[1]).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation 2',
    });
    expect(bundle.videoStatus).toBe('missing');
    expect(bundle.manualStatus).toBe('missing');
  });

  it('keeps installed PlayStation 2 titles playable while carrying box disc video and manual context', () => {
    const result = extractSubjectMatch('God of War PS2');
    const media = resolvePreferredMedia(result.game, 'God of War PS2');
    const bundle = buildConsoleMediaBundle(result.game, 'God of War PS2', {
      images: media.images,
      video: media.video,
    });

    expect(result.game).toMatchObject({
      title: 'God of War',
      platform: 'Sony Playstation 2',
      playableMetadata: true,
      knowledgeMetadata: true,
    });
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
    });
    expect(bundle.contextMedia[0]).toMatchObject({ folder: 'Box - Front' });
    expect(bundle.contextMedia[1]).toMatchObject({ folder: 'Disc' });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(bundle.videoStatus).toBe('found');
    expect(bundle.manualStatus).toBe('found');
  });

  it('keeps explicit PlayStation 2 disc requests primary while retaining box context', () => {
    const result = extractDeweyArtworkSubjectMatch('show me the Final Fantasy X PlayStation 2 disc');
    const media = resolvePreferredMedia(result.game, 'show me the Final Fantasy X PlayStation 2 disc');
    const bundle = buildConsoleMediaBundle(result.game, 'show me the Final Fantasy X PlayStation 2 disc');

    expect(media.primaryMedia).toMatchObject({
      folder: 'Disc',
      platform: 'Sony Playstation 2',
    });
    expect(bundle.contextMedia[0]).toMatchObject({ folder: 'Box - Front' });
    expect(bundle.contextMedia[1]).toMatchObject({ folder: 'Disc' });
  });

  it('uses Dewey KB metadata for PlayStation 3 artwork-only titles without marking them playable', () => {
    const result = extractDeweyArtworkSubjectMatch('Tell me about Batman Arkham Asylum PS3');

    expect(result.matchStrategy).toBe('dewey_artwork_media_only');
    expect(result.game).toMatchObject({
      title: 'Batman: Arkham Asylum',
      platform: 'Sony Playstation 3',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });

    const media = resolvePreferredMedia(result.game, 'Tell me about Batman Arkham Asylum PS3');
    const bundle = buildConsoleMediaBundle(result.game, 'Tell me about Batman Arkham Asylum PS3', {
      images: media.images,
      video: media.video,
    });

    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
      sourceTree: 'dewey_artwork',
    });
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
    });
    expect(bundle.contextMedia[1]).toMatchObject({
      kind: 'video',
      platform: 'Sony Playstation 3',
    });
    expect(bundle.videoStatus).toBe('found');
    expect(bundle.manualStatus).toBe('missing');
  });

  it('keeps installed PlayStation 3 titles playable while carrying box video and disc context', () => {
    const result = extractSubjectMatch('God of War III PS3');
    const media = resolvePreferredMedia(result.game, 'God of War III PS3');
    const bundle = buildConsoleMediaBundle(result.game, 'God of War III PS3', {
      images: media.images,
      video: media.video,
    });

    expect(result.game).toMatchObject({
      title: 'God of War III',
      platform: 'Sony Playstation 3',
      playableMetadata: true,
      knowledgeMetadata: true,
    });
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
    });
    expect(bundle.contextMedia[0]).toMatchObject({ folder: 'Box - Front' });
    expect(bundle.contextMedia[1]).toMatchObject({ kind: 'video' });
    expect(bundle.contextMedia[2]).toMatchObject({ folder: 'Disc' });
    expect(bundle.videoStatus).toBe('found');
    expect(bundle.manualStatus).toBe('missing');
  });

  it('keeps explicit PlayStation 3 disc requests primary while retaining box and video context', () => {
    const result = extractSubjectMatch('show me the God of War III PlayStation 3 disc');
    const media = resolvePreferredMedia(result.game, 'show me the God of War III PlayStation 3 disc');
    const bundle = buildConsoleMediaBundle(result.game, 'show me the God of War III PlayStation 3 disc');

    expect(media.primaryMedia).toMatchObject({
      folder: 'Disc',
      platform: 'Sony Playstation 3',
    });
    expect(bundle.contextMedia[0]).toMatchObject({ folder: 'Box - Front' });
    expect(bundle.contextMedia[1]).toMatchObject({ kind: 'video' });
    expect(bundle.contextMedia[2]).toMatchObject({ folder: 'Disc' });
  });

  it('does not let PlayStation 3 artwork fallback turn a base title into a numbered sequel', () => {
    const result = extractDeweyArtworkSubjectMatch('Street Fighter PS3');

    expect(result.game).toBeNull();
    expect(['dewey_artwork_none', 'dewey_artwork_preferred_platform_miss']).toContain(result.matchStrategy);
  });

  it('locks PSP and PlayStation Portable wording to the playable PSP platform', () => {
    expect(getPreferredPlatformsFromQuery('show me PSP Tekken 6 box art')).toEqual(['Sony PSP']);
    expect(getPreferredPlatformsFromQuery('show me PlayStation Portable God of War')).toEqual(['Sony PSP']);

    const tekken = extractSubjectMatch('show me PSP Tekken 6 box art');
    const godOfWar = extractSubjectMatch('show me PlayStation Portable God of War');

    expect(tekken.game).toMatchObject({
      title: 'Tekken 6',
      platform: 'Sony PSP',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(godOfWar.game).toMatchObject({
      title: 'God of War: Ghost of Sparta',
      platform: 'Sony PSP',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(extractSubjectMatch('Tell me about God of War PlayStation Portable').game).toMatchObject({
      title: 'God of War: Ghost of Sparta',
      platform: 'Sony PSP',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(getPreferredPlatformsFromQuery('show me PSP Tekken 6 box art')).not.toContain('Sony Playstation');
    expect(getPreferredPlatformsFromQuery('show me PSP Tekken 6 box art')).not.toContain('Sony Playstation 2');
    expect(getPreferredPlatformsFromQuery('show me PSP Tekken 6 box art')).not.toContain('Sony Playstation 3');
  });

  it('locks Wii U wording to playable Wii U without absorbing Ware, VC, or base Wii', () => {
    expect(getPreferredPlatformsFromQuery('show me Mario Kart 8 Wii U box art')).toEqual(['Nintendo Wii U']);
    expect(getPreferredPlatformsFromQuery('show me Mario Kart 8 Nintendo WiiU box art')).toEqual(['Nintendo Wii U']);
    expect(getPreferredPlatformsFromQuery('show me Axiom Verge Wii U Ware')).toEqual(['Nintendo Wii U Ware']);
    expect(getPreferredPlatformsFromQuery('show me Earthbound Wii U VC')).toEqual(['Nintendo Wii U VC']);
    expect(getPreferredPlatformsFromQuery('show me Mario Kart 8 Wii U box art')).not.toContain('Nintendo Wii');

    const marioKart = extractSubjectMatch('show me Mario Kart 8 Wii U box art');
    const breathOfTheWild = extractSubjectMatch('show me The Legend of Zelda Breath of the Wild Wii U');

    expect(marioKart.game).toMatchObject({
      title: 'Mario Kart 8',
      platform: 'Nintendo Wii U',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(breathOfTheWild.game).toMatchObject({
      title: 'The Legend of Zelda: Breath of the Wild',
      platform: 'Nintendo Wii U',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
  });

  it('uses PSP console photo media without falling back to generic PlayStation', () => {
    const result = extractDeweyArtworkSubjectMatch('show me Sony PSP console');

    expect(getPreferredPlatformsFromQuery('show me Sony PSP console')).toEqual(['Sony PSP']);
    expect(result).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'Sony PSP Console',
        platform: 'Sony PSP',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });

    const media = resolvePreferredMedia(result.game, 'show me Sony PSP console');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Console Photo',
      platform: 'Sony PSP',
      sourceTree: 'dewey_artwork',
    });
  });

  it('keeps PSP Minis playable while bridging PlayStation Minis artwork', () => {
    expect(getPreferredPlatformsFromQuery('show me History Ice Road Truckers PSP Minis')).toEqual(['Sony PSP Minis']);
    expect(getPreferredPlatformsFromQuery('show me History Ice Road Truckers PlayStation Minis')).toEqual(['Sony PSP Minis']);
    expect(getPreferredPlatformsFromQuery('show me PlayStation Minis')).toEqual(['Sony PSP Minis']);
    expect(getPreferredPlatformsFromQuery('show me PlayStation Minis')).not.toContain('Sony Playstation');

    const subject = extractSubjectMatch('show me History Ice Road Truckers PSP Minis');
    expect(subject.game).toMatchObject({
      title: 'History: Ice Road Truckers',
      platform: 'Sony PSP Minis',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(extractSubjectMatch('Tell me about History Ice Road Truckers PlayStation Minis').game).toMatchObject({
      title: 'History: Ice Road Truckers',
      platform: 'Sony PSP Minis',
      playableMetadata: true,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });

    const artwork = extractDeweyArtworkSubjectMatch('show me History Ice Road Truckers PlayStation Minis');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        platform: 'Sony PSP Minis',
        archivePlatform: 'Sony Playstation Minis',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.knowledgeMetadata).not.toBe(true);
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me History Ice Road Truckers PlayStation Minis');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation Minis',
      sourceTree: 'dewey_artwork',
    });
  });

  it('locks Future Pinball wording to archive-only local media without claiming generic pinball', () => {
    expect(getPreferredPlatformsFromQuery('show me Black Pyramid Future Pinball box art')).toEqual(['Future Pinball']);
    expect(getPreferredPlatformsFromQuery('show me Bad Cats FuturePinball video')).toEqual(['Future Pinball']);
    expect(getPreferredPlatformsFromQuery('show me Bubble Bobble Future Pinball')).toEqual(['Future Pinball']);
    expect(getPreferredPlatformsFromQuery('show me Pinball FX')).not.toContain('Future Pinball');
    expect(getPreferredPlatformsFromQuery('show me pinball games')).not.toContain('Future Pinball');

    const artwork = extractDeweyArtworkSubjectMatch('show me Black Pyramid Future Pinball box art');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'Black Pyramid',
        platform: 'Future Pinball',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me Black Pyramid Future Pinball box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Future Pinball',
      sourceTree: 'dewey_artwork',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Box - Front']);
    expect(media.video).toMatchObject({
      folder: 'Video - Snap',
      platform: 'Future Pinball',
      sourceTree: 'dewey_artwork',
    });
  });

  it('locks GOG.com wording to archive-only local media without claiming adjacent PC buckets', () => {
    expect(getPreferredPlatformsFromQuery('show me Baldurs Gate GOG.com box art')).toEqual(['GOG.com']);
    expect(getPreferredPlatformsFromQuery('show me Arcanum GOG gameplay screenshot')).toEqual(['GOG.com']);
    expect(getPreferredPlatformsFromQuery('show me Beneath a Steel Sky Good Old Games logo')).toEqual(['GOG.com']);
    expect(getPreferredPlatformsFromQuery('show me Baldurs Gate PC GAMES')).not.toContain('GOG.com');
    expect(getPreferredPlatformsFromQuery('show me Baldurs Gate Windows')).not.toContain('GOG.com');
    expect(getPreferredPlatformsFromQuery('show me Baldurs Gate DOS Box')).not.toContain('GOG.com');
    expect(getPreferredPlatformsFromQuery('show me GOG Galaxy')).not.toContain('GOG.com');

    const artwork = extractDeweyArtworkSubjectMatch('show me Baldurs Gate GOG.com box art');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'baldurs gate',
        platform: 'GOG.com',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me Baldurs Gate GOG.com box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'GOG.com',
      sourceTree: 'dewey_artwork',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Box - Front']);
  });

  it('locks ScummVM wording to archive-only local media without claiming adjacent runtime buckets', () => {
    expect(getPreferredPlatformsFromQuery('show me tentacle ScummVM video')).toEqual(['ScummVM']);
    expect(getPreferredPlatformsFromQuery('show me samnmax ScummVM logo')).toEqual(['ScummVM']);
    expect(getPreferredPlatformsFromQuery('show me monkey ScummVM box art')).toEqual(['ScummVM']);
    expect(getPreferredPlatformsFromQuery('show me sky Scumm VM video')).toEqual(['ScummVM']);
    expect(getPreferredPlatformsFromQuery('show me Monkey Island DOS Box')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me Aladdin Microsoft MS-DOS')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me samnmax Windows')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me Baldurs Gate GOG.com')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me Battle Fantasia TeknoParrot')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me VM games')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me ScummVM launcher')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me arcade games')).not.toContain('ScummVM');
    expect(getPreferredPlatformsFromQuery('show me MAME games')).not.toContain('ScummVM');

    const artwork = extractDeweyArtworkSubjectMatch('show me monkey ScummVM box art');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'monkey',
        platform: 'ScummVM',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me monkey ScummVM box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'ScummVM',
      sourceTree: 'dewey_artwork',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Box - Front']);
  });

  it('locks DOS Box wording to archive-only video/logo media without claiming Microsoft MS-DOS', () => {
    expect(getPreferredPlatformsFromQuery('show me 10th Frame DOS Box video')).toEqual(['DOS Box']);
    expect(getPreferredPlatformsFromQuery('show me Abuse DOSBox logo')).toEqual(['DOS Box']);
    expect(getPreferredPlatformsFromQuery('show me Aladdin DOS')).toEqual(['Microsoft MS-DOS']);
    expect(getPreferredPlatformsFromQuery('show me Aladdin Microsoft MS-DOS')).toEqual(['Microsoft MS-DOS']);
    expect(getPreferredPlatformsFromQuery('show me Aladdin Windows 3.x')).not.toContain('DOS Box');
    expect(getPreferredPlatformsFromQuery('show me Aladdin PC GAMES')).not.toContain('DOS Box');
    expect(getPreferredPlatformsFromQuery('show me Aladdin GOG.com')).not.toContain('DOS Box');
    expect(getPreferredPlatformsFromQuery('show me DOS Box launcher')).not.toContain('DOS Box');

    const artwork = extractDeweyArtworkSubjectMatch('show me 10th Frame DOS Box video');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: '10th Frame',
        platform: 'DOS Box',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me 10th Frame DOS Box video');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Video - Snap',
      platform: 'DOS Box',
      sourceTree: 'dewey_artwork',
      kind: 'video',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Clear Logo']);
  });

  it('locks explicit OpenBOR wording to archive-only video/logo media without claiming adjacent runtime buckets', () => {
    expect(getPreferredPlatformsFromQuery('show me A Tale of Vengeance OpenBOR video')).toEqual(['OpenBOR']);
    expect(getPreferredPlatformsFromQuery('show me Avengers - United Battle Force Open BOR video')).toEqual(['OpenBOR']);
    expect(getPreferredPlatformsFromQuery('show me Battle Toads OpenBOR logo')).toEqual(['OpenBOR']);
    expect(getPreferredPlatformsFromQuery('show me X-Men OpenBOR video')).toEqual(['OpenBOR']);
    expect(getPreferredPlatformsFromQuery('show me Battle Toads arcade')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me Battle Toads MAME')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me Battle Toads Windows')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me Battle Toads DOS Box')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me Battle Toads ScummVM')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me BOR games')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me beat em up games')).not.toContain('OpenBOR');
    expect(getPreferredPlatformsFromQuery('show me OpenBOR launcher')).not.toContain('OpenBOR');

    const artwork = extractDeweyArtworkSubjectMatch('show me A Tale of Vengeance OpenBOR video');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'A Tale of Vengeance',
        platform: 'OpenBOR',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me A Tale of Vengeance OpenBOR video');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Video - Snap',
      platform: 'OpenBOR',
      sourceTree: 'dewey_artwork',
      kind: 'video',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Clear Logo']);
  });

  it('locks Big Fish Games wording to archive-only logo media without claiming genre or store wording', () => {
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden Big Fish Games logo')).toEqual(['Big Fish Games']);
    expect(getPreferredPlatformsFromQuery('show me Aloha Solitaire BigFishGames logo')).toEqual(['Big Fish Games']);
    expect(getPreferredPlatformsFromQuery('show me Awakening - The Dreamless Castle BigFish Games')).toEqual(['Big Fish Games']);
    expect(getPreferredPlatformsFromQuery('show me fish games')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me fishing games')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me hidden object games')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me casual games')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Big Fish launcher')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Big Fish Games store')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Sea Bass Fishing big fish')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden Windows')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden DOS Box')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden GOG.com')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden ScummVM')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden OpenBOR')).not.toContain('Big Fish Games');
    expect(getPreferredPlatformsFromQuery('show me Abyss - The Wraiths of Eden TeknoParrot')).not.toContain('Big Fish Games');

    const artwork = extractDeweyArtworkSubjectMatch('show me Abyss - The Wraiths of Eden Big Fish Games logo');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'Abyss - The Wraiths of Eden',
        platform: 'Big Fish Games',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me Abyss - The Wraiths of Eden Big Fish Games logo');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Clear Logo',
      platform: 'Big Fish Games',
      sourceTree: 'dewey_artwork',
      kind: 'image',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Clear Logo']);
    expect(media.video).toBeNull();
  });

  it('locks broad Windows wording to archive-only local media without claiming adjacent runtime buckets', () => {
    expect(getPreferredPlatformsFromQuery('show me Ben10 Windows box art')).toEqual(['Windows']);
    expect(getPreferredPlatformsFromQuery('show me Batman Arkham Asylum GOTY Edition Windows gameplay screenshot')).toEqual(['Windows']);
    expect(getPreferredPlatformsFromQuery('show me Batman Arkham Knight Windows title screen')).toEqual(['Windows']);
    expect(getPreferredPlatformsFromQuery('show me Akimbot Windows logo')).toEqual(['Windows']);
    expect(getPreferredPlatformsFromQuery('show me Bad Mojo Windows 3.x')).toEqual(['Microsoft Windows 3.x']);
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 PC GAMES')).not.toContain('Windows');
    expect(getPreferredPlatformsFromQuery('show me Aladdin DOS Box')).not.toContain('Windows');
    expect(getPreferredPlatformsFromQuery('show me Aladdin Microsoft MS-DOS')).not.toContain('Windows');
    expect(getPreferredPlatformsFromQuery('show me Baldurs Gate GOG.com')).not.toContain('Windows');
    expect(getPreferredPlatformsFromQuery('show me Battle Fantasia TeknoParrot')).not.toContain('Windows');
    expect(getPreferredPlatformsFromQuery('show me Windows launcher')).not.toContain('Windows');
    expect(getPreferredPlatformsFromQuery('show me Windows store')).not.toContain('Windows');

    const artwork = extractDeweyArtworkSubjectMatch('show me Ben10 Windows box art');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'Ben10',
        platform: 'Windows',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me Ben10 Windows box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Windows',
      sourceTree: 'dewey_artwork',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Box - Front']);
  });

  it('locks explicit TeknoParrot wording to canonical archive-only media without claiming generic arcade', () => {
    expect(getPreferredPlatformsFromQuery('show me Blade Arcus from Shining TeknoParrot box art')).toEqual(['TeknoParrot']);
    expect(getPreferredPlatformsFromQuery('show me Battle Fantasia Tekno Parrot video')).toEqual(['TeknoParrot']);
    expect(getPreferredPlatformsFromQuery('show me Aliens Armageddon TeknoParrot cabinet')).toEqual(['TeknoParrot']);
    expect(getPreferredPlatformsFromQuery('show me Alpine Racer TeknoParrot marquee')).toEqual(['TeknoParrot']);
    expect(getPreferredPlatformsFromQuery('show me Ballistics TeknoParrot logo')).toEqual(['TeknoParrot']);
    expect(getPreferredPlatformsFromQuery('show me Battle Fantasia arcade')).not.toContain('TeknoParrot');
    expect(getPreferredPlatformsFromQuery('show me Battle Fantasia MAME')).not.toContain('TeknoParrot');
    expect(getPreferredPlatformsFromQuery('show me Blade Arcus from Shining Windows')).not.toContain('TeknoParrot');
    expect(getPreferredPlatformsFromQuery('show me Blade Arcus from Shining PC GAMES')).not.toContain('TeknoParrot');

    const artwork = extractDeweyArtworkSubjectMatch('show me Blade Arcus from Shining TeknoParrot box art');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'Blade Arcus from Shining',
        platform: 'TeknoParrot',
        archivePlatform: 'teknoparrot',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });

    const media = resolvePreferredMedia(artwork.game, 'show me Blade Arcus from Shining TeknoParrot box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'TeknoParrot',
      sourceTree: 'dewey_artwork',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Box - Front']);
  });

  it('locks explicit PC GAMES wording to archive-only local media without claiming adjacent runtime buckets', () => {
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 PC GAMES box art')).toEqual(['PC GAMES']);
    expect(getPreferredPlatformsFromQuery('show me GRID PC Games gameplay screenshot')).toEqual(['PC GAMES']);
    expect(getPreferredPlatformsFromQuery('show me Abobos Big Adventure PC GAMES video')).toEqual(['PC GAMES']);
    expect(getPreferredPlatformsFromQuery('show me 007 Quantum of Solace PC Games title screen')).toEqual(['PC GAMES']);
    expect(getPreferredPlatformsFromQuery("show me Assassin's Creed PCGames logo")).toEqual(['PC GAMES']);
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 PC')).not.toContain('PC GAMES');
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 Windows')).not.toContain('PC GAMES');
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 DOS Box')).not.toContain('PC GAMES');
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 Steam')).not.toContain('PC GAMES');
    expect(getPreferredPlatformsFromQuery('show me Devil May Cry 4 PC Gun Games')).not.toContain('PC GAMES');

    const artwork = extractDeweyArtworkSubjectMatch('show me Devil May Cry 4 PC GAMES box art');
    expect(artwork).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      game: {
        title: 'Devil May Cry 4',
        platform: 'PC GAMES',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
    });
    expect(artwork.game.notes).toContain('Local Dewey artwork archive media');

    const media = resolvePreferredMedia(artwork.game, 'show me Devil May Cry 4 PC GAMES box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'PC GAMES',
      sourceTree: 'dewey_artwork',
    });
    expect(media.images.map(item => item.folder)).toEqual(['Box - Front']);
  });

  it('locks explicit GameCube wording to the installed GameCube media bundle', () => {
    for (const query of [
      'Mario Kart: Double Dash!! GameCube',
      'Tell me about Mario Kart Double Dash on Nintendo GameCube',
    ]) {
      const result = extractSubjectMatch(query);

      expect(result.game).toMatchObject({
        title: 'Mario Kart: Double Dash!!',
        platform: 'Nintendo GameCube',
      });
      expect([
        'exact_or_alias_preferred_platform',
        'title_regex_preferred_platform',
      ]).toContain(result.matchStrategy);

      const media = resolvePreferredMedia(result.game, query);
      const bundle = buildConsoleMediaBundle(result.game, query, {
        images: media.images,
        video: media.video,
      });

      expect(media.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Nintendo GameCube',
      });
      expect(media.video).toMatchObject({
        kind: 'video',
        platform: 'Nintendo GameCube',
      });
      expect(bundle.manualStatus).toBe('found');
      expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    }
  });

  it('uses Dewey KB metadata for GameCube artwork-only titles with video and missing-manual diagnostics', () => {
    const result = extractDeweyArtworkSubjectMatch('Tell me about Metroid Prime on GCN');

    expect(result.matchStrategy).toBe('dewey_artwork_media_only');
    expect(result.game).toMatchObject({
      title: 'Metroid Prime',
      platform: 'Nintendo GameCube',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });

    const media = resolvePreferredMedia(result.game, 'Tell me about Metroid Prime on GCN');
    const bundle = buildConsoleMediaBundle(result.game, 'Tell me about Metroid Prime on GCN', {
      images: media.images,
      video: media.video,
    });

    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo GameCube',
      sourceTree: 'dewey_artwork',
    });
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo GameCube',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.videoStatus).toBe('found');
    expect(bundle.manualStatus).toBe('missing');
  });

  it('refuses arcade fallback when an explicit GameCube title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter GameCube');

    expect(result).toMatchObject({
      game: null,
      matchedTitle: 'street fighter',
      preferredPlatform: 'Nintendo GameCube',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
  });

  it('does not treat bare GC as a GameCube platform lock', () => {
    const preferredPlatforms = getPreferredPlatformsFromQuery('GC Metroid Prime');

    expect(preferredPlatforms).not.toContain('Nintendo GameCube');
  });

  it.each([
    ["Bonk's Adventure TurboGrafx-16", "Bonk's Adventure"],
    ['Blazing Lazers TG16', 'Blazing Lazers'],
    ['R-Type TG-16', 'R-Type'],
    ['Splatterhouse PC Engine', 'Splatterhouse'],
  ])('locks %s to the TurboGrafx-16 media bundle', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'NEC TurboGrafx-16',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'NEC TurboGrafx-16',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(bundle.manualStatus).toBe('found');
  });

  it('lets explicit TurboGrafx context override arcade-family overlap', () => {
    const result = extractSubjectMatch("Galaga '90 TurboGrafx");

    expect(result.game).toMatchObject({
      title: "Galaga '90",
      platform: 'NEC TurboGrafx-16',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
  });

  it('does not treat bare NEC or PCE as a TurboGrafx-16 hard lock', () => {
    expect(getPreferredPlatformsFromQuery('show me NEC Bonk box art')).not.toContain('NEC TurboGrafx-16');
    expect(getPreferredPlatformsFromQuery('show me PCE Bonk box art')).not.toContain('NEC TurboGrafx-16');
    expect(getPreferredPlatformsFromQuery("show me Bonk's Adventure TurboGrafx-CD box art")).not.toContain('NEC TurboGrafx-16');
    expect(getPreferredPlatformsFromQuery("show me Bonk's Adventure PC Engine CD box art")).not.toContain('NEC TurboGrafx-16');

    const bareNec = extractSubjectMatch('NEC Bonk');
    expect(bareNec.game?.platform).not.toBe('NEC TurboGrafx-16');
  });

  it('does not substitute arcade media when an explicit TurboGrafx title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter TurboGrafx-16');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('NEC TurboGrafx-16');
  });

  it('keeps missing TurboGrafx manuals diagnostic-only', () => {
    const result = extractSubjectMatch("Devil's Crush: Naxat Pinball TG16");
    const bundle = buildConsoleMediaBundle(result.game, "Devil's Crush: Naxat Pinball TG16");

    expect(result.game).toMatchObject({
      title: "Devil's Crush: Naxat Pinball",
      platform: 'NEC TurboGrafx-16',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manuals).toEqual([]);
    expect(bundle.primaryManual).toBeNull();
    expect(bundle.manualStatus).toBe('missing');
  });

  it('can identify a media-only Dewey artwork title when LaunchBox metadata has no match', () => {
    const result = extractDeweyArtworkSubjectMatch('show me NES Artwork Only Quest box art');

    expect(result.matchStrategy).toBe('dewey_artwork_media_only');
    expect(result.game).toMatchObject({
      title: 'Artwork Only Quest',
      platform: 'Nintendo Entertainment System',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });

    const media = resolvePreferredMedia(result.game, 'show me NES Artwork Only Quest box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      sourceTree: 'dewey_artwork',
    });
  });

  it('asks for platform clarification when Dewey artwork has arcade and console media for a bare title', () => {
    const result = extractDeweyArtworkSubjectMatch('show me Donkey Kong box art');

    expect(result).toMatchObject({
      needsClarification: true,
      requestedTitle: 'donkey kong',
      matchStrategy: 'dewey_artwork_platform_ambiguous',
    });
    expect(result.candidates).toEqual(expect.arrayContaining([
      expect.objectContaining({ platform: 'Arcade MAME', context: 'arcade' }),
      expect.objectContaining({ platform: 'Nintendo Entertainment System', context: 'console' }),
    ]));
  });

  it('can surface Dewey artwork Video - Snap clips as local video media', () => {
    const media = resolvePreferredMedia(
      consoleGame('Super Mario Bros.', 'Nintendo Entertainment System'),
      'show me the video snap for NES Super Mario Bros',
    );

    expect(media.requestedMediaFound).toBe(true);
    expect(media.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      sourceTree: 'dewey_artwork',
    });
    expect(media.primaryMedia.url).toContain('Video%20-%20Snap');
  });

  it('builds console context bundles with box art, video snap, and manuals', () => {
    const bundle = buildConsoleMediaBundle(
      consoleGame('Super Mario Bros.', 'Nintendo Entertainment System'),
      'Tell me about Super Mario Bros on NES',
    );

    expect(bundle.manualStatus).toBe('found');
    expect(bundle.primaryManual).toMatchObject({
      kind: 'manual',
      folder: 'Manual',
      sourceTree: 'launchbox_manuals',
    });
    expect(bundle.primaryManual.url).toContain('/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros..pdf');
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
    expect(bundle.contextMedia[1]).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
    });
  });

  it('builds a full NES bundle for Zelda shorthand with local video and manual', () => {
    const subject = extractSubjectMatch('Legends of Zelda NES');
    expect(subject.game).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
    });

    const bundle = buildConsoleMediaBundle(
      subject.game,
      'Legends of Zelda NES',
    );

    expect(bundle.manualStatus).toBe('found');
    expect(bundle.primaryManual).toMatchObject({
      kind: 'manual',
      folder: 'Manual',
      sourceTree: 'launchbox_manuals',
    });
    expect(bundle.primaryManual.url).toContain('/api/launchbox/manual/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda.pdf');
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
    expect(bundle.contextMedia[1]).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      selectedVideoFilename: 'The Legend of Zelda-01.mp4',
    });
  });

  it('routes screenshot NES shorthand aliases to the intended NES titles', () => {
    const cases = [
      ['Super Mario 3 NES', 'Super Mario Bros. 3'],
      ['Super Mario Bros. 3 NES', 'Super Mario Bros. 3'],
      ['Cheetah-Man 2', 'Cheetahmen II'],
      ['Cheetah-Man 2 NES', 'Cheetahmen II'],
      ['How about this one, Cheetah-Man 2?', 'Cheetahmen II'],
    ];

    for (const [query, expectedTitle] of cases) {
      const result = extractSubjectMatch(query);

      expect(result.game).toMatchObject({
        title: expectedTitle,
        platform: 'Nintendo Entertainment System',
      });
      expect(result.matchStrategy).not.toBe('none');
      expect(result.matchedTitle).not.toBe('one');
    }
  });

  it('locks explicit NES Pac-Man wording to the NES media bundle', () => {
    for (const query of ['Pacman NES', 'Pac-Man NES', 'Show me a Pac-Man for the NES.']) {
      const subject = extractSubjectMatch(query);

      expect(subject.game).toMatchObject({
        title: 'Pac-Man',
        platform: 'Nintendo Entertainment System',
      });
      expect([
        'exact_or_alias_preferred_platform',
        'title_regex_preferred_platform',
      ]).toContain(subject.matchStrategy);

      const media = resolvePreferredMedia(subject.game, query);
      const bundle = buildConsoleMediaBundle(subject.game, query, {
        images: media.images,
        video: media.video,
      });

      expect(media.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Nintendo Entertainment System',
      });
      expect(media.video).toMatchObject({
        kind: 'video',
        platform: 'Nintendo Entertainment System',
      });
      expect(bundle.manualStatus).toBe('found');
      expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    }
  });

  it('refuses arcade fallback when an explicit NES title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter NES');

    expect(result).toMatchObject({
      game: null,
      matchedTitle: 'street fighter',
      preferredPlatform: 'Nintendo Entertainment System',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
  });

  it('locks explicit SNES wording to the SNES media bundle', () => {
    const cases = [
      ['Super Mario World SNES', 'Super Mario World'],
      ['Tell me about Super Mario World on Super Nintendo', 'Super Mario World'],
      ['Show me Super Metroid SNES', 'Super Metroid'],
    ];

    for (const [query, expectedTitle] of cases) {
      const subject = extractSubjectMatch(query);

      expect(subject.game).toMatchObject({
        title: expectedTitle,
        platform: 'Super Nintendo Entertainment System',
      });
      expect([
        'exact_or_alias_preferred_platform',
        'title_regex_preferred_platform',
      ]).toContain(subject.matchStrategy);

      const media = resolvePreferredMedia(subject.game, query);
      const bundle = buildConsoleMediaBundle(subject.game, query, {
        images: media.images,
        video: media.video,
      });

      expect(media.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Super Nintendo Entertainment System',
      });
      expect(media.video).toMatchObject({
        kind: 'video',
        platform: 'Super Nintendo Entertainment System',
      });
      expect(bundle.manualStatus).toBe('found');
      expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    }
  });

  it('uses preferred SNES platform context for NBA Jam without losing arcade override support', () => {
    const snesResult = extractSubjectMatch('NBA Jam Super Nintendo');

    expect(snesResult.game).toMatchObject({
      title: 'NBA Jam',
      platform: 'Super Nintendo Entertainment System',
    });

    const arcadeResult = extractSubjectMatch('Show me the NBA Jam arcade cabinet');
    expect(arcadeResult.game).toMatchObject({
      title: 'NBA Jam',
      platform: 'Arcade MAME',
    });
  });

  it('refuses arcade fallback when an explicit SNES title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter SNES');

    expect(result).toMatchObject({
      game: null,
      matchedTitle: 'street fighter',
      preferredPlatform: 'Super Nintendo Entertainment System',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
  });

  it('keeps representative NES media turns on box art while carrying video and manual context', () => {
    const cases = [
      ['Super Mario 3 NES', 'Super Mario Bros. 3', 'found'],
      ['Super Mario Bros. 3 NES', 'Super Mario Bros. 3', 'found'],
      ['Stadium Events NES', 'Stadium Events', 'found'],
      ['Little Samson NES', 'Little Samson', 'found'],
      ['Panic Restaurant NES', 'Panic Restaurant', 'found'],
      ['DuckTales NES', 'DuckTales', 'found'],
      ['The Legend of Zelda NES', 'The Legend of Zelda', 'found'],
      ['Cheetah-Man 2 NES', 'Cheetahmen II', 'missing'],
    ];

    for (const [query, expectedTitle, expectedManualStatus] of cases) {
      const subject = extractSubjectMatch(query);
      expect(subject.game).toMatchObject({
        title: expectedTitle,
        platform: 'Nintendo Entertainment System',
      });

      const media = resolvePreferredMedia(subject.game, query);
      const bundle = buildConsoleMediaBundle(subject.game, query, {
        images: media.images,
        video: media.video,
      });

      expect(media.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Nintendo Entertainment System',
      });
      expect(media.video).toMatchObject({
        kind: 'video',
        platform: 'Nintendo Entertainment System',
      });
      expect(bundle.manualStatus).toBe(expectedManualStatus);
      expect(bundle.contextMedia[0]).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
      });
      expect(bundle.contextMedia.map(item => item.kind)).toContain('video');
      if (expectedManualStatus === 'found') {
        expect(bundle.contextMedia.map(item => item.kind)).toContain('manual');
        expect(bundle.primaryManual).toMatchObject({
          kind: 'manual',
          folder: 'Manual',
        });
      } else {
        expect(bundle.manuals).toEqual([]);
        expect(bundle.primaryManual).toBeNull();
      }
    }
  });

  it('allows explicit NES gameplay requests to use video primary while keeping box and manual context', () => {
    const subject = extractSubjectMatch('show me gameplay of Little Samson NES');

    expect(subject.game).toMatchObject({
      title: 'Little Samson',
      platform: 'Nintendo Entertainment System',
    });

    const media = resolvePreferredMedia(subject.game, 'show me gameplay of Little Samson NES');
    const bundle = buildConsoleMediaBundle(subject.game, 'show me gameplay of Little Samson NES', {
      images: media.images,
      video: media.video,
    });

    expect(media.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      platform: 'Nintendo Entertainment System',
    });
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
  });

  it('keeps missing console manuals visible in diagnostics without breaking media', () => {
    const bundle = buildConsoleMediaBundle(
      consoleGame('Rollerball', 'Nintendo Entertainment System'),
      'Tell me about Rollerball on NES',
    );

    expect(bundle.manualStatus).toBe('missing');
    expect(bundle.manuals).toEqual([]);
    expect(bundle.primaryManual).toBeNull();
    expect(bundle.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
  });

  it('does not apply console context bundles to arcade cabinet subjects', () => {
    const bundle = buildConsoleMediaBundle(game('Galaga'), 'Show me the Galaga arcade cabinet');

    expect(bundle).toMatchObject({
      contextMedia: [],
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
    });
  });

  it('still resolves explicit NES Super Mario Bros 2 box art to the sequel', () => {
    const result = extractSubjectMatch('show me NES Super Mario Bros 2 box art');

    expect(result.game).toMatchObject({
      title: 'Super Mario Bros. 2',
      platform: 'Nintendo Entertainment System',
    });

    const media = resolvePreferredMedia(result.game, 'show me NES Super Mario Bros 2 box art');
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
    });
    expect(media.primaryMedia.url).toContain('Super%20Mario%20Bros.%202-01.png');
  });

  it('resolves the corrected Rollerball NES wording to the exact NES title', () => {
    const result = extractSubjectMatch('No, I meant Rollerball, the video game from NES.');

    expect(result.game).toMatchObject({
      title: 'Rollerball',
      platform: 'Nintendo Entertainment System',
    });

    const media = resolvePreferredMedia(result.game, 'show me Rollerball NES box art');
    expect(media.requestedMediaFound).toBe(true);
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
    });
    expect(media.primaryMedia.url).toContain('Rollerball-01.png');
  });

  it('recognizes the console platform aliases Dewey advertises', () => {
    expect(getPreferredPlatformsFromQuery('show me PSX Final Fantasy disc')).toContain('Sony Playstation');
    expect(getPreferredPlatformsFromQuery('show me PlayStation 1 Final Fantasy disc')).toContain('Sony Playstation');
    expect(getPreferredPlatformsFromQuery('show me PS One Final Fantasy disc')).toContain('Sony Playstation');
    expect(getPreferredPlatformsFromQuery('show me PS2 Tekken art')).toContain('Sony Playstation 2');
    expect(getPreferredPlatformsFromQuery('show me PlayStation2 Tekken art')).toContain('Sony Playstation 2');
    expect(getPreferredPlatformsFromQuery('show me PS3 Batman art')).toContain('Sony Playstation 3');
    expect(getPreferredPlatformsFromQuery('show me PlayStation3 Batman art')).toContain('Sony Playstation 3');
    expect(getPreferredPlatformsFromQuery('show me Sony Tekken art')).not.toContain('Sony Playstation');
    expect(getPreferredPlatformsFromQuery('show me PSX Tekken art')).not.toContain('Sony Playstation 2');
    expect(getPreferredPlatformsFromQuery('show me PS2 Batman art')).not.toContain('Sony Playstation 3');
    expect(getPreferredPlatformsFromQuery('show me PSP Batman art')).not.toContain('Sony Playstation 3');
    expect(getPreferredPlatformsFromQuery('show me GameCube F-Zero GX box art')).toContain('Nintendo GameCube');
    expect(getPreferredPlatformsFromQuery('show me Super Mario Bros from the Wii')).toContain('Nintendo Wii');
    expect(getPreferredPlatformsFromQuery('what Super Mario games were for the Wii U')).toEqual(['Nintendo Wii U']);
    expect(getPreferredPlatformsFromQuery('show me Dreamcast Soulcalibur cover')).toContain('Sega Dreamcast');
    expect(getPreferredPlatformsFromQuery('show me Saturn Daytona cover')).toContain('Sega Saturn');
    expect(getPreferredPlatformsFromQuery('show me 32X Doom cover')).toContain('Sega 32X');
    expect(getPreferredPlatformsFromQuery('show me Atari 2600 Adventure box art')).toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me 2600 Adventure box art')).toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me Atari VCS Adventure box art')).toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me Atari Adventure box art')).not.toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me VCS Adventure box art')).not.toContain('Atari 2600');
  });

  it('resolves corrected Dragon Lair answer text without rewriting real Dragon Slayer titles', () => {
    const corrected = extractSubjectMatch("Ah, 'Jogging's Lair' sounds like Dragon's Lair. I'll bring up the cabinet for you.");
    expect(corrected.game.title).toBe("Dragon's Lair");
    expect(corrected.game.platform).toBe('Daphne');
    expect(corrected.game.title).not.toBe('Dragon Slayer');
    expect(corrected.game.title).not.toContain('Time Warp');

    const dragonSlayer = extractSubjectMatch('show me gameplay of Dragon Slayer');
    expect(dragonSlayer.game.title).toBe('Dragon Slayer');
    expect(dragonSlayer.game.platform).toBe('Sega Genesis');
  });

  it.each([
    ['Sega Genesis Sonic the Hedgehog', 'Sonic the Hedgehog'],
    ['Sonic the Hedgehog Genesis', 'Sonic the Hedgehog'],
    ['Sonic the Hedgehog Mega Drive', 'Sonic the Hedgehog'],
    ['Mortal Kombat Genesis', 'Mortal Kombat'],
    ['NBA Jam Genesis', 'NBA Jam'],
    ['Phantasy Star IV Genesis', 'Phantasy Star IV'],
    ['Shinobi III Genesis', 'Shinobi III: Return of the Ninja Master'],
    ['Streets of Rage 2 Genesis', 'Streets of Rage 2'],
  ])('locks %s to the Genesis media bundle', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Genesis',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Genesis',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it.each([
    ['Golden Axe Genesis', 'Golden Axe'],
    ['Altered Beast Mega Drive', 'Altered Beast'],
  ])('resolves %s through verified Genesis artwork-only media', (message, expectedTitle) => {
    const result = extractDeweyArtworkSubjectMatch(message);

    expect(result).toMatchObject({
      matchStrategy: 'dewey_artwork_media_only',
      mediaOnlyArchiveMatch: true,
    });
    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Genesis',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Genesis',
      sourceTree: 'dewey_artwork',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manualStatus).toBe('missing');
  });

  it.each([
    ['Sega Dreamcast Crazy Taxi', 'Crazy Taxi'],
    ['Crazy Taxi Dreamcast', 'Crazy Taxi'],
    ['Tell me about Soulcalibur on Dreamcast', 'Soulcalibur'],
    ['Sonic Adventure DC', 'Sonic Adventure'],
  ])('locks %s to the Dreamcast media bundle', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Dreamcast',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Dreamcast',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(bundle.manualStatus).toBe('found');
  });

  it('lets explicit Dreamcast context override arcade-family overlap', () => {
    const result = extractSubjectMatch('Crazy Taxi Dreamcast');

    expect(result.game).toMatchObject({
      title: 'Crazy Taxi',
      platform: 'Sega Dreamcast',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
  });

  it('does not treat bare Sega as a Dreamcast platform lock', () => {
    expect(getPreferredPlatformsFromQuery('show me Sega Crazy Taxi box art')).not.toContain('Sega Dreamcast');

    const bareSega = extractSubjectMatch('Sega Crazy Taxi');
    expect(bareSega.game?.platform).not.toBe('Sega Dreamcast');
  });

  it('does not substitute arcade media when an explicit Dreamcast title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter Dreamcast');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('Sega Dreamcast');
  });

  it('keeps missing Dreamcast videos truthful while preserving box/manual context', () => {
    const result = extractSubjectMatch('Jet Set Radio Dreamcast');
    const media = resolvePreferredMedia(result.game, 'Jet Set Radio Dreamcast');
    const bundle = buildConsoleMediaBundle(result.game, 'Jet Set Radio Dreamcast');

    expect(result.game).toMatchObject({
      title: 'Jet Set Radio',
      platform: 'Sega Dreamcast',
    });
    expect(media.video).toBeNull();
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Dreamcast',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'manual']));
    expect(bundle.contextMedia.map(item => item.kind)).not.toContain('video');
    expect(bundle.manualStatus).toBe('found');
  });

  it.each([
    ['Metroid Fusion GBA', 'Metroid Fusion', 'found'],
    ['Tell me about Metroid Fusion on Game Boy Advance', 'Metroid Fusion', 'found'],
    ['Show me Sonic Advance GBA', 'Sonic Advance', 'missing'],
    ['Metroid Zero Mission GameBoy Advance', 'Metroid: Zero Mission', 'found'],
    ['Mario Kart GBA', 'Mario Kart: Super Circuit', 'found'],
    ['Advance Wars GBA', 'Advance Wars', 'missing'],
  ])('locks %s to the GBA media bundle', (message, expectedTitle, expectedManualStatus) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy Advance',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy Advance',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manualStatus).toBe(expectedManualStatus);
  });

  it('does not treat bare Game Boy or Advance as a GBA platform lock', () => {
    expect(getPreferredPlatformsFromQuery('show me Metroid Fusion for Game Boy')).toEqual(['Nintendo Game Boy']);
    expect(getPreferredPlatformsFromQuery('show me Advance Wars')).toEqual([]);
  });

  it('lets explicit GBA context override a wrong-platform Mario Kart alias', () => {
    const result = extractSubjectMatch('Mario Kart Nintendo Game Boy Advance');

    expect(result.game).toMatchObject({
      title: 'Mario Kart: Super Circuit',
      platform: 'Nintendo Game Boy Advance',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
    expect(['mario kart', 'mario kart super circuit']).toContain(result.matchedTitle);
  });

  it('does not substitute another platform when an explicit platform title is missing there', () => {
    const result = extractSubjectMatch('Sega Genesis Street Fighter');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('Sega Genesis');
  });

  it('does not substitute another platform when an explicit GBA title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter GBA');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('Nintendo Game Boy Advance');
  });

  it.each([
    ['Tetris Game Boy', 'Tetris', 'found'],
    ['Tell me about Tetris on Game Boy', 'Tetris', 'found'],
    ['Show me Super Mario Land GB', 'Super Mario Land', 'found'],
    ["The Legend of Zelda: Link's Awakening Game Boy", "The Legend of Zelda: Link's Awakening", 'found'],
    ['Metroid II Game Boy', 'Metroid II: Return of Samus', 'missing'],
    ["Kirby's Dream Land GB", "Kirby's Dream Land", 'missing'],
    ['Donkey Kong Game Boy', 'Donkey Kong', 'found'],
    ['Pac-Man Game Boy', 'Pac-Man', 'found'],
  ])('locks %s to the Game Boy media bundle', (message, expectedTitle, expectedManualStatus) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manualStatus).toBe(expectedManualStatus);
  });

  it('does not treat GBA or Game Boy Color wording as a Game Boy platform lock', () => {
    expect(getPreferredPlatformsFromQuery('show me Metroid Fusion for GBA')).toEqual(['Nintendo Game Boy Advance']);
    expect(getPreferredPlatformsFromQuery('show me Tetris for Game Boy Color')).toEqual(['Nintendo Game Boy Color']);
    expect(getPreferredPlatformsFromQuery('show me Tetris for GBC')).toEqual(['Nintendo Game Boy Color']);
  });

  it.each([
    ['Pac-Man Nintendo Game Boy', 'Pac-Man'],
    ['Donkey Kong Nintendo Game Boy', 'Donkey Kong'],
  ])('lets explicit Game Boy context override arcade overlap for %s', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
  });

  it('does not substitute arcade media when an explicit Game Boy title is missing there', () => {
    const result = extractSubjectMatch('1942 Game Boy');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('1942');
    expect(result.preferredPlatform).toBe('Nintendo Game Boy');
  });

  it.each([
    ['Pac-Man Atari 2600', 'Pac-Man'],
    ['Space Invaders 2600', 'Space Invaders'],
    ['Tell me about Adventure on Atari 2600', 'Adventure'],
    ['Asteroids Atari VCS', 'Asteroids'],
  ])('locks %s to the Atari 2600 media bundle', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 2600',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari 2600',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manualStatus).toBe('found');
  });

  it.each([
    ['Pac-Man Atari 2600', 'Pac-Man'],
    ['Donkey Kong Atari 2600', 'Donkey Kong'],
  ])('lets explicit Atari 2600 context override arcade overlap for %s', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 2600',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
  });

  it('does not treat bare Atari or bare VCS as an Atari 2600 platform lock', () => {
    expect(getPreferredPlatformsFromQuery('show me Atari Pac-Man box art')).not.toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me VCS Pac-Man box art')).not.toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me Atari 5200 Pac-Man box art')).not.toContain('Atari 2600');
    expect(getPreferredPlatformsFromQuery('show me Atari 7800 Pac-Man box art')).not.toContain('Atari 2600');

    const bareAtari = extractSubjectMatch('Atari Pac-Man');
    const bareVcs = extractSubjectMatch('VCS Pac-Man');
    expect(bareAtari.game?.platform).not.toBe('Atari 2600');
    expect(bareVcs.game?.platform).not.toBe('Atari 2600');
  });

  it('does not substitute arcade media when an explicit Atari 2600 title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter Atari 2600');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('Atari 2600');
  });

  it.each([
    ['Galaga Atari 7800', 'Galaga'],
    ['Galaga 7800', 'Galaga'],
    ['Tell me about Food Fight on Atari 7800', 'Food Fight'],
    ['Robotron: 2084 Atari 7800', 'Robotron: 2084'],
  ])('locks %s to the Atari 7800 media bundle', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 7800',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari 7800',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manualStatus).toBe('found');
  });

  it.each([
    ['Galaga Atari 7800', 'Galaga'],
    ['Donkey Kong Atari 7800', 'Donkey Kong'],
  ])('lets explicit Atari 7800 context override arcade overlap for %s', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 7800',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
  });

  it('does not treat bare Atari as an Atari 7800 platform lock', () => {
    expect(getPreferredPlatformsFromQuery('show me Atari Galaga box art')).not.toContain('Atari 7800');
    expect(getPreferredPlatformsFromQuery('show me Atari 2600 Galaga box art')).not.toContain('Atari 7800');
    expect(getPreferredPlatformsFromQuery('show me Atari VCS Galaga box art')).not.toContain('Atari 7800');
    expect(getPreferredPlatformsFromQuery('show me Atari Lynx Galaga box art')).not.toContain('Atari 7800');

    const bareAtari = extractSubjectMatch('Atari Galaga');
    expect(bareAtari.game?.platform).not.toBe('Atari 7800');
  });

  it('does not substitute arcade media when an explicit Atari 7800 title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter Atari 7800');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('Atari 7800');
  });

  it('keeps missing Atari 7800 manuals diagnostic-only', () => {
    const result = extractSubjectMatch('Super Huey UH-1X Atari 7800');
    const bundle = buildConsoleMediaBundle(result.game, 'Super Huey UH-1X Atari 7800');

    expect(result.game).toMatchObject({
      title: 'Super Huey UH-1X',
      platform: 'Atari 7800',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manuals).toEqual([]);
    expect(bundle.primaryManual).toBeNull();
    expect(bundle.manualStatus).toBe('missing');
  });

  it.each([
    ['California Games Atari Lynx', 'California Games'],
    ['California Games Lynx', 'California Games'],
    ['Tell me about Blue Lightning on Atari Lynx', 'Blue Lightning'],
  ])('locks %s to the Atari Lynx media bundle', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari Lynx',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(result.matchStrategy);

    const media = resolvePreferredMedia(result.game, message);
    const bundle = buildConsoleMediaBundle(result.game, message);
    expect(media.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari Lynx',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manualStatus).toBe('found');
  });

  it.each([
    ['Rampage Atari Lynx', 'Rampage'],
    ['Double Dragon Lynx', 'Double Dragon'],
  ])('lets explicit Atari Lynx context override arcade overlap for %s', (message, expectedTitle) => {
    const result = extractSubjectMatch(message);

    expect(result.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari Lynx',
    });
    expect(['exact_or_alias_preferred_platform', 'title_regex_preferred_platform']).toContain(result.matchStrategy);
  });

  it('does not treat bare Atari as an Atari Lynx platform lock', () => {
    expect(getPreferredPlatformsFromQuery('show me Atari Rampage box art')).not.toContain('Atari Lynx');
    expect(getPreferredPlatformsFromQuery('show me Atari 2600 Rampage box art')).not.toContain('Atari Lynx');
    expect(getPreferredPlatformsFromQuery('show me Atari 7800 Rampage box art')).not.toContain('Atari Lynx');
    expect(getPreferredPlatformsFromQuery('show me Atari VCS Rampage box art')).not.toContain('Atari Lynx');

    const bareAtari = extractSubjectMatch('Atari Rampage');
    expect(bareAtari.game?.platform).not.toBe('Atari Lynx');
  });

  it('does not substitute arcade media when an explicit Atari Lynx title is missing there', () => {
    const result = extractSubjectMatch('Street Fighter Atari Lynx');

    expect(result.game).toBeNull();
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(result.matchStrategy);
    expect(result.matchedTitle).toBe('street fighter');
    expect(result.preferredPlatform).toBe('Atari Lynx');
  });

  it('keeps missing Atari Lynx manuals diagnostic-only', () => {
    const result = extractSubjectMatch('Raiden Atari Lynx');
    const bundle = buildConsoleMediaBundle(result.game, 'Raiden Atari Lynx');

    expect(result.game).toMatchObject({
      title: 'Raiden',
      platform: 'Atari Lynx',
    });
    expect(bundle.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(bundle.manuals).toEqual([]);
    expect(bundle.primaryManual).toBeNull();
    expect(bundle.manualStatus).toBe('missing');
  });

  it('does not let Wii platform-qualified Super Mario Bros requests fall back to NES', () => {
    const wii = extractSubjectMatch('Show me Super Mario Bros. from the Wii.');
    const wiiU = extractSubjectMatch('Show me Super Mario Bros. from the Wii U.');

    expect(wii.game).toBeNull();
    expect(wii.matchStrategy).toBe('title_regex_preferred_platform_miss');
    expect(wii.matchedTitle).toBe('super mario bros');
    expect(wii.preferredPlatform).toBe('Nintendo Wii');
    expect(wiiU.game).toBeNull();
    expect(wiiU.matchStrategy).toBe('title_regex_preferred_platform_miss');
    expect(wiiU.matchedTitle).toBe('super mario bros');
    expect(wiiU.preferredPlatform).toBe('Nintendo Wii U');

    const wiiArtwork = extractDeweyArtworkSubjectMatch('Show me Super Mario Bros. from the Wii.');
    const wiiUArtwork = extractDeweyArtworkSubjectMatch('Show me Super Mario Bros. from the Wii U.');

    expect(wiiArtwork.game).toMatchObject({
      title: 'Super Mario Bros',
      platform: 'Nintendo Wii',
    });
    expect(wiiUArtwork.game).toMatchObject({
      title: 'Super Mario Bros',
      platform: 'Nintendo Wii U',
    });
  });

  it('returns a cardable local video alternate when corrected Dragon Lair cabinet art is missing', () => {
    const result = extractSubjectMatch("Ah, 'Jogging's Lair' sounds like Dragon's Lair. I'll bring up the cabinet for you.");
    const media = resolvePreferredMedia(result.game, "Ah, 'Jogging's Lair' sounds like Dragon's Lair. I'll bring up the cabinet for you.");

    expect(media.requestedMediaFound).toBe(false);
    expect(media.requestedMediaType).toBe('Arcade - Cabinet');
    expect(media.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      platform: 'Daphne',
    });
    expect(media.primaryMedia.url).toContain('Dragon_s%20Lair-01.mp4');
  });

  it('falls back to another platform art when preferred arcade media is empty', () => {
    const result = extractSubjectMatch('show me the cabinet for Fallback Fighter');

    expect(result.game.title).toBe('Fallback Fighter');
    expect(result.game.platform).toBe('Arcade MAME');

    const media = resolvePreferredMedia(result.game, 'show me the cabinet for Fallback Fighter');
    expect(media.crossPlatformAlternateUsed).toBe(true);
    expect(media.requestedMediaFound).toBe(false);
    expect(media.resolvedGame).toMatchObject({
      title: 'Fallback Fighter',
      platform: 'Super Nintendo Entertainment System',
    });
    expect(media.originalResolvedGame).toMatchObject({
      title: 'Fallback Fighter',
      platform: 'Arcade MAME',
    });
    expect(media.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Super Nintendo Entertainment System',
    });
  });

  it('uses equivalent Arcade Dewey artwork for Arcade MAME cabinet requests before box-art fallback', () => {
    const result = resolvePreferredMedia(game('Pac Man'), 'show me a Pac-Man arcade cabinet');

    expect(result.requestedMediaFound).toBe(true);
    expect(result.crossPlatformAlternateUsed).toBe(false);
    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Arcade - Cabinet',
      platform: 'Arcade',
      sourceTree: 'dewey_artwork',
    });
    expect(result.primaryMedia.url).toContain('Pac-Man-01.png');
  });

  it('uses equivalent Arcade Dewey artwork for Ms. Pac-Man cabinet requests before box-art fallback', () => {
    const result = resolvePreferredMedia(game('Ms. Pac-Man'), 'show me a Ms. Pac-Man arcade cabinet');

    expect(result.requestedMediaFound).toBe(true);
    expect(result.crossPlatformAlternateUsed).toBe(false);
    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Arcade - Cabinet',
      platform: 'Arcade',
      sourceTree: 'dewey_artwork',
    });
    expect(result.primaryMedia.url).toContain('Ms.%20Pac-Man-01.png');
  });

  it('resolves LaunchBox-sanitized colon filenames in the live image probe', () => {
    const result = resolvePreferredMedia(game('Pac-Man: 25th Anniversary Edition'), 'show me a gameplay screenshot');

    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
    });
    expect(result.primaryMedia.url).toContain('Pac-Man_%2025th%20Anniversary%20Edition-01.png');
  });

  it('resolves LaunchBox-sanitized apostrophe filenames in the live image probe', () => {
    const result = resolvePreferredMedia(game("Ghouls'n Ghosts"), 'show me a gameplay screenshot');

    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
    });
    expect(result.primaryMedia.url).toContain('Ghouls_n%20Ghosts-01.png');
  });

  it('prefers the unsuffixed base image before region variants', () => {
    const result = resolvePreferredMedia(game('Galaga'), 'show me a gameplay screenshot');

    expect(result.primaryMedia.url).toContain('Galaga-01.png');
    expect(result.primaryMedia.url).not.toContain('Galaga%20(USA)-01.png');
  });

  it('selects region variants in deterministic alphabetical order', () => {
    const result = resolvePreferredMedia(game('Region Fighter'), 'show me a gameplay screenshot');

    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
    });
    expect(result.primaryMedia.url).toContain('Region%20Fighter%20(Japan)-01.png');
  });

  it('falls through to the live probe when indexed files were deleted', () => {
    const result = resolvePreferredMedia(game('Shadow Probe'), 'show me a gameplay screenshot');

    expect(result.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
    });
    expect(result.primaryMedia.url).toContain('Shadow%20Probe-02.png');
  });

  it('normalizes ampersand titles and R.K. cabinet wording to the local arcade cabinet', () => {
    const subject = extractSubjectMatch('Show me Run & Gun, R.K. Cabinet.');

    expect(subject).toMatchObject({
      matchStrategy: 'title_regex_preferred_platform',
      matchedTitle: 'run and gun',
    });
    expect(subject.game).toMatchObject({
      title: 'Run and Gun',
      platform: 'Arcade MAME',
    });

    const media = resolveAllArcadeMedia('Show me Run & Gun, R.K. Cabinet.');

    expect(media).toMatchObject({
      found: true,
      game: { title: 'Run and Gun', platform: 'Arcade MAME' },
      diagnostic: { reason: 'arcade_media_gallery' },
    });
    expect(media.media[0]).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
  });

  it('scans completed narration for related arcade titles without matching the primary subject', () => {
    const matches = scanTextForArcadeTitles(
      'Run and Gun feels like a bridge toward NBA Jam, and the crowd energy also recalls Galaga.',
      'Run and Gun',
    );

    expect(matches).toEqual(['NBA Jam', 'Galaga']);
  });

  it('prefers longer related titles over overlapping shorter titles', () => {
    const matches = scanTextForArcadeTitles(
      'The rhythm is closer to Ms. Pac-Man than the original Pac-Man maze.',
      '',
    );

    expect(matches[0]).toBe('Ms. Pac-Man');
  });

  it('skips console-only titles and hyphenated style phrases in related scans', () => {
    const matches = scanTextForArcadeTitles(
      'This has Asteroids-style movement, but Rollerball is only a home-console fixture here.',
      '',
    );

    expect(matches).toEqual([]);
  });

  it('skips generic outcome phrases like THE END in related scans', () => {
    const matches = scanTextForArcadeTitles(
      'This one keeps going until every city is gone, then the screen flashes THE END.',
      'Missile Command',
    );

    expect(matches).toEqual([]);
  });

  it('limits related title scans to two arcade cabinets in narration order', () => {
    const matches = scanTextForArcadeTitles(
      'Galaga comes up first, then NBA Jam, then Ms. Pac-Man as a third reference.',
      '',
      5,
    );

    expect(matches).toEqual(['Galaga', 'NBA Jam']);
  });
});
