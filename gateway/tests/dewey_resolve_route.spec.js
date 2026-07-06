import express from 'express';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import request from 'supertest';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, jest } from '@jest/globals';

let app;
let tempRoot;
let originalDriveRoot;
let originalIndexPath;
let originalKnowledgeIndexPath;
let originalWebFallback;
let originalLlmFirst;
let originalFetch;
let deweyResolveRoutes;

const writeFile = (relativePath, content = 'fixture') => {
  const fullPath = path.join(tempRoot, relativePath);
  fs.mkdirSync(path.dirname(fullPath), { recursive: true });
  fs.writeFileSync(fullPath, content);
};

const makeDeweyArtworkEntry = ({ platform, imageType, filename, titleKey, mediaKind = 'image' }) => ({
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

const knowledgeGame = ({
  title,
  platform = 'Sony Playstation',
  releaseYear = '1998',
  notes = 'Fixture Dewey KB entry.',
  imageTypes = ['Box - Front'],
  videos = [],
}) => ({
  title,
  platform,
  developer: 'Fixture Developer',
  publisher: 'Fixture Publisher',
  genre: 'Action',
  releaseYear,
  notes,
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
  hasArtwork: imageTypes.length > 0,
});

const webResponse = () => ({
  ok: true,
  status: 200,
  statusText: 'OK',
  json: async () => ({
    query: {
      pages: {
        1: {
          title: 'File:No Local Media Game cabinet.jpg',
          imageinfo: [{
            thumburl: 'https://example.test/no-local-cabinet-thumb.jpg',
            url: 'https://example.test/no-local-cabinet.jpg',
            thumbmime: 'image/jpeg',
            mime: 'image/jpeg',
            descriptionurl: 'https://commons.wikimedia.org/wiki/File:No_Local_Media_Game_cabinet.jpg',
            extmetadata: {
              Artist: { value: 'Archive contributor' },
              LicenseShortName: { value: 'CC BY-SA' },
            },
          }],
        },
      },
    },
  }),
});

const makePlatformXml = () => {
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Arcade MAME.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\puckman.zip</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>Original Pac-Man arcade game.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1980-10-26</ReleaseDate>
    <Title>Pac Man</Title>
    <Genre>Maze / Collect</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\mspacman.zip</ApplicationPath>
    <Developer>General Computer</Developer>
    <Notes>Standalone Ms. Pac-Man arcade sequel.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Midway</Publisher>
    <ReleaseDate>1982-01-13</ReleaseDate>
    <Title>Ms. Pac-Man</Title>
    <Genre>Maze / Collect</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\localalt.zip</ApplicationPath>
    <Developer>Test Dev</Developer>
    <Notes>Has local box art but no cabinet art.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Test Pub</Publisher>
    <ReleaseDate>1984-01-01</ReleaseDate>
    <Title>Local Alternate Game</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\nolocal.zip</ApplicationPath>
    <Developer>Test Dev</Developer>
    <Notes>No local image fixtures.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Test Pub</Publisher>
    <ReleaseDate>1985-01-01</ReleaseDate>
    <Title>No Local Media Game</Title>
    <Genre>Action</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\robotron.zip</ApplicationPath>
    <Developer>Vid Kidz</Developer>
    <Notes>Original arcade release with a local video snap.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Williams</Publisher>
    <ReleaseDate>1982-01-01</ReleaseDate>
    <Title>Robotron: 2084</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\galaga.zip</ApplicationPath>
    <Developer>Namco</Developer>
    <Notes>Original Galaga arcade cabinet fixture.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Namco</Publisher>
    <ReleaseDate>1981-09-01</ReleaseDate>
    <Title>Galaga</Title>
    <Genre>Shooter</Genre>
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
    <ApplicationPath>..\\Roms\\MAME\\nbajam.zip</ApplicationPath>
    <Developer>Midway</Developer>
    <Notes>Original NBA Jam arcade cabinet.</Notes>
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
    <ApplicationPath>..\\Roms\\MAME\\webfail.zip</ApplicationPath>
    <Developer>Test Dev</Developer>
    <Notes>No local media and web fails.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Test Pub</Publisher>
    <ReleaseDate>1986-01-01</ReleaseDate>
    <Title>Web Fail Game</Title>
    <Genre>Action</Genre>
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
    <Notes>Arcade-only shooter fixture for platform miss contracts.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Capcom</Publisher>
    <ReleaseDate>1984-12-01</ReleaseDate>
    <Title>1942</Title>
    <Genre>Shooter</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\sonic.zip</ApplicationPath>
    <Developer>Sega</Developer>
    <Notes>Arcade Sonic fixture used to prove platform hints do not collapse to MAME.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>1993-01-01</ReleaseDate>
    <Title>Sonic The Hedgehog</Title>
    <Genre>Platform</Genre>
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
</LaunchBox>`);
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Atari Lynx.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Atari 2600.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Atari2600\\et.a26</ApplicationPath>
    <Developer>Atari</Developer>
    <Notes>Atari 2600 licensed game.</Notes>
    <Platform>Atari 2600</Platform>
    <Publisher>Atari</Publisher>
    <ReleaseDate>1982-12-01</ReleaseDate>
    <Title>E.T. the Extra-Terrestrial</Title>
    <Genre>Adventure</Genre>
  </Game>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Atari 7800.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Nintendo Entertainment System.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
</LaunchBox>`);
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Super Nintendo Entertainment System.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sony PSP Minis.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Daphne.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Nintendo Game Boy.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Nintendo GameCube.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Nintendo Wii U.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'NEC TurboGrafx-16.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sega Genesis.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sega Naomi.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sega Dreamcast.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\Dreamcast\\crazy-taxi.chd</ApplicationPath>
    <Developer>Hitmaker</Developer>
    <Notes>Home conversion of the Naomi arcade game.</Notes>
    <Platform>Sega Dreamcast</Platform>
    <Publisher>Sega</Publisher>
    <ReleaseDate>2000-01-24</ReleaseDate>
    <Title>Crazy Taxi</Title>
    <Genre>Driving</Genre>
  </Game>
  <Game>
    <ApplicationPath>..\\Roms\\Dreamcast\\sonic-adventure.chd</ApplicationPath>
    <Developer>Sonic Team</Developer>
    <Notes>Dreamcast Sonic action platformer fixture.</Notes>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Nintendo Game Boy Advance.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
};

beforeAll(async () => {
  originalDriveRoot = process.env.AA_DRIVE_ROOT;
  originalIndexPath = process.env.DEWEY_IMAGE_INDEX_PATH;
  originalKnowledgeIndexPath = process.env.DEWEY_KNOWLEDGE_INDEX_PATH;
  originalWebFallback = process.env.DEWEY_WEB_IMAGE_FALLBACK;
  originalLlmFirst = process.env.DEWEY_LLM_FIRST;
  originalFetch = global.fetch;

  tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'aa-dewey-route-'));
  process.env.AA_DRIVE_ROOT = tempRoot;
  process.env.DEWEY_IMAGE_INDEX_PATH = path.join(tempRoot, 'backend', 'data', 'dewey_image_index.json');
  process.env.DEWEY_KNOWLEDGE_INDEX_PATH = path.join(tempRoot, 'backend', 'data', 'dewey_knowledge_index.json');
  process.env.DEWEY_WEB_IMAGE_FALLBACK = '1';
  fs.mkdirSync(path.dirname(process.env.DEWEY_IMAGE_INDEX_PATH), { recursive: true });
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Nintendo Entertainment System',
    'Box - Front',
    'Artwork Only Quest (USA)-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Nintendo Entertainment System',
    'Console Photo',
    'Nintendo Entertainment System Console-01.jpg',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Nintendo Entertainment System',
    'Controller',
    'Nintendo Entertainment System Controller-01.jpg',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Nintendo Entertainment System',
    'Accessories',
    'Nintendo Entertainment System Zapper-01.jpg',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation',
    'Box - Front',
    'Metal Gear Solid-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation',
    'Video - Snap',
    'Metal Gear Solid-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation',
    'Box - Front',
    'Final Fantasy VII-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation',
    'Disc',
    'Final Fantasy VII (USA) (Disc 1)-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 2',
    'Box - Front',
    'Final Fantasy X-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 2',
    'Disc',
    'Final Fantasy X-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 2',
    'Box - Front',
    'Metal Gear Solid 2-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 2',
    'Disc',
    'Metal Gear Solid 2-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 2',
    'Video - Snap',
    'Metal Gear Solid 2-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Box - Front',
    'Batman Arkham Asylum-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Video - Snap',
    'Batman Arkham Asylum-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Box - Front',
    'God of War III-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Video - Snap',
    'God of War III-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Disc',
    'God of War III-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Box - Front',
    'Grand Theft Auto V-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Video - Snap',
    'Grand Theft Auto V-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Box - Front',
    'NBA Jam-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Video - Snap',
    'NBA Jam-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Disc',
    'NBA Jam-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Box - Front',
    'Ridge Racer 7-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Video - Snap',
    'Ridge Racer 7-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Box - Front',
    'Street Fighter IV-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sony Playstation 3',
    'Video - Snap',
    'Street Fighter IV-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sega Dreamcast',
    'Console Photo',
    'Sega Dreamcast Console-01.jpg',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Nintendo Game Boy',
    'Console Photo',
    'Nintendo Game Boy Console-01.jpg',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Arcade MAME',
    'Arcade - Marquee',
    'NES-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Arcade',
    'Arcade - Cabinet',
    'Pac-Man-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Arcade',
    'Arcade - Cabinet',
    'Ms. Pac-Man-01.png',
  ));
  writeFile(path.join(
    'LaunchBox',
    'Images',
    'Arcade MAME',
    'Box - Front',
    'Pac Man-01.png',
  ));
  writeFile(path.join(
    'LaunchBox',
    'Images',
    'Arcade MAME',
    'Box - Front',
    'Ms. Pac-Man-01.png',
  ));
  writeFile(path.join(
    'LaunchBox',
    'Images',
    'Sega Genesis',
    'Box - Front',
    'Sonic the Hedgehog-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sega Genesis',
    'Box - Front',
    'Streets of Rage 2-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sega Genesis',
    'Box - Front',
    'Golden Axe-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Sega Genesis',
    'Box - Front',
    'Altered Beast-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'ScummVM',
    'Video - Snap',
    'tentacle-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'ScummVM',
    'Clear Logo',
    'samnmax-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'ScummVM',
    'Box - Front',
    'monkey-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'ScummVM',
    'Video - Snap',
    'sky-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'OpenBOR',
    'Video - Snap',
    'A Tale of Vengeance-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'OpenBOR',
    'Clear Logo',
    'A Tale of Vengeance-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'OpenBOR',
    'Video - Snap',
    'Avengers - United Battle Force-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'OpenBOR',
    'Clear Logo',
    'Battle Toads-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'OpenBOR',
    'Video - Snap',
    'X-Men-01.mp4',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Big Fish Games',
    'Clear Logo',
    '9 - The Dark Side of Notre Dame-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Big Fish Games',
    'Clear Logo',
    'Abyss - The Wraiths of Eden-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Big Fish Games',
    'Clear Logo',
    'Aloha Solitaire-01.png',
  ));
  writeFile(path.join(
    'Dewey Images Artwork for Arcade Assistant General Questions',
    'Big Fish Games',
    'Clear Logo',
    'Awakening - The Dreamless Castle-01.png',
  ));
  const artworkEntries = [
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Box - Front',
      filename: 'Artwork Only Quest (USA)-01.png',
      titleKey: 'artwork only quest',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Console Photo',
      filename: 'Nintendo Entertainment System Console-01.jpg',
      titleKey: 'nintendo entertainment system console',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Controller',
      filename: 'Nintendo Entertainment System Controller-01.jpg',
      titleKey: 'nintendo entertainment system controller',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Entertainment System',
      imageType: 'Accessories',
      filename: 'Nintendo Entertainment System Zapper-01.jpg',
      titleKey: 'nintendo entertainment system zapper',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Dreamcast',
      imageType: 'Console Photo',
      filename: 'Sega Dreamcast Console-01.jpg',
      titleKey: 'sega dreamcast console',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy',
      imageType: 'Console Photo',
      filename: 'Nintendo Game Boy Console-01.jpg',
      titleKey: 'nintendo game boy console',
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
      filename: 'Final Fantasy VII-01.png',
      titleKey: 'final fantasy vii',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sony Playstation',
      imageType: 'Disc',
      filename: 'Final Fantasy VII (USA) (Disc 1)-01.png',
      titleKey: 'final fantasy vii usa',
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
      platform: 'Commodore 64',
      imageType: 'Box - Front',
      filename: 'The Last Ninja-01.png',
      titleKey: 'the last ninja',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Video - Snap',
      filename: 'The Last Ninja-01.mp4',
      titleKey: 'the last ninja',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Screenshot - Game Title',
      filename: 'The Last Ninja-01.png',
      titleKey: 'the last ninja',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Clear Logo',
      filename: 'The Last Ninja-01.png',
      titleKey: 'the last ninja',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Box - Front',
      filename: 'The Last Ninja-01.png',
      titleKey: 'the last ninja',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Screenshot - Game Title',
      filename: 'The Last Ninja-01.png',
      titleKey: 'the last ninja',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Box - Front',
      filename: '1943 - The Battle of Midway-01.png',
      titleKey: '1943 the battle of midway',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Screenshot - Gameplay',
      filename: '1943 - The Battle of Midway-01.png',
      titleKey: '1943 the battle of midway',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Video - Snap',
      filename: '1943 - The Battle of Midway-01.mp4',
      titleKey: '1943 the battle of midway',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Screenshot - Game Title',
      filename: '1943 - The Battle of Midway-01.png',
      titleKey: '1943 the battle of midway',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Clear Logo',
      filename: '1943 - The Battle of Midway-01.png',
      titleKey: '1943 the battle of midway',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Screenshot - Game Title',
      filename: 'Addams Family, The-01.png',
      titleKey: 'addams family the',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Clear Logo',
      filename: 'Addams Family, The-01.png',
      titleKey: 'addams family the',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Screenshot - Gameplay',
      filename: 'Alien Storm-01.png',
      titleKey: 'alien storm',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Clear Logo',
      filename: 'Alien Storm-01.png',
      titleKey: 'alien storm',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Screenshot - Gameplay',
      filename: '221b Baker Street-01.png',
      titleKey: '221b baker street',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari ST',
      imageType: 'Clear Logo',
      filename: '221b Baker Street-01.png',
      titleKey: '221b baker street',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Box - Front',
      filename: 'Karateka (USA)-01.png',
      titleKey: 'karateka usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Clear Logo',
      filename: 'Karateka-01.png',
      titleKey: 'karateka',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Box - Front',
      filename: "Bard's Tale, The (USA) (Disk 1)-01.png",
      titleKey: 'bard s tale the usa disk 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Clear Logo',
      filename: "Bard's Tale, The-01.png",
      titleKey: 'bard s tale the',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Box - Front',
      filename: '221b Baker Street (USA) (Disk 1 Side A)-01.png',
      titleKey: '221b baker street usa disk 1 side a',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Clear Logo',
      filename: '221b Baker Street-01.png',
      titleKey: '221b baker street',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Box - Front',
      filename: 'Prince of Persia (USA) (Disk 1)-01.png',
      titleKey: 'prince of persia usa disk 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Apple II',
      imageType: 'Clear Logo',
      filename: 'Prince of Persia-01.png',
      titleKey: 'prince of persia',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Box - Front',
      filename: 'Knight Lore (Europe)-01.png',
      titleKey: 'knight lore europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Video - Snap',
      filename: 'Knight Lore (Europe)-01.mp4',
      titleKey: 'knight lore europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Screenshot - Gameplay',
      filename: 'Knight Lore (Europe)-01.png',
      titleKey: 'knight lore europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Clear Logo',
      filename: 'Knight Lore (Europe)-01.png',
      titleKey: 'knight lore europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Box - Front',
      filename: '1942 (Europe)-01.png',
      titleKey: '1942 europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Video - Snap',
      filename: '1942 (Europe)-01.mp4',
      titleKey: '1942 europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Box - Front',
      filename: 'AbadiaDelCrimenLa-01.png',
      titleKey: 'abadia del crimen la',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Screenshot - Game Title',
      filename: 'AbadiaDelCrimenLa-01.png',
      titleKey: 'abadia del crimen la',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Clear Logo',
      filename: 'AbadiaDelCrimenLa-01.png',
      titleKey: 'abadia del crimen la',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Box - Front',
      filename: 'Bubble Bobble (Europe)-01.png',
      titleKey: 'bubble bobble europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Video - Snap',
      filename: 'Bubble Bobble (Europe)-01.mp4',
      titleKey: 'bubble bobble europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Screenshot - Game Title',
      filename: 'BubbleBobble-01.png',
      titleKey: 'bubblebobble',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sinclair ZX Spectrum',
      imageType: 'Clear Logo',
      filename: 'Bubble Bobble (Europe)-01.png',
      titleKey: 'bubble bobble europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Box - Front',
      filename: '1942 (Europe)-01.png',
      titleKey: '1942 europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Video - Snap',
      filename: '1942 (Europe)-01.mp4',
      titleKey: '1942 europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Clear Logo',
      filename: '1942 (Europe)-01.png',
      titleKey: '1942 europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Box - Front',
      filename: 'Addams Family, The (Europe)-01.png',
      titleKey: 'addams family the europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Video - Snap',
      filename: 'Addams Family, The (Europe)-01.mp4',
      titleKey: 'addams family the europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Clear Logo',
      filename: 'Addams Family, The (Europe)-01.png',
      titleKey: 'addams family the europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Box - Front',
      filename: '3D Snooker (Europe)-01.png',
      titleKey: '3d snooker europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Video - Snap',
      filename: '3D Snooker (Europe)-01.mp4',
      titleKey: '3d snooker europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Amstrad CPC',
      imageType: 'Clear Logo',
      filename: '3D Snooker (Europe)-01.png',
      titleKey: '3d snooker europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Video - Snap',
      filename: 'Akumajou Dracula (1993)(Konami)(Hdf)-01.mp4',
      titleKey: 'akumajou dracula 1993 konami hdf',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Box - Front',
      filename: 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png',
      titleKey: 'akumajou dracula 1993 konami hdf',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Screenshot - Game Title',
      filename: 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png',
      titleKey: 'akumajou dracula 1993 konami hdf',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Clear Logo',
      filename: 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png',
      titleKey: 'akumajou dracula 1993 konami hdf',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Video - Snap',
      filename: 'A-Jax (1989)(Craig)-01.mp4',
      titleKey: 'a jax 1989 craig',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Box - Front',
      filename: 'A-Jax (1989)(Konami)(Hdf)-01.png',
      titleKey: 'a jax 1989 konami hdf',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Screenshot - Game Title',
      filename: 'Afterburner II (1989)(Dempa)(Disk 1 of 2)-01.png',
      titleKey: 'afterburner ii 1989 dempa disk 1 of 2',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sharp X68000',
      imageType: 'Box - Front',
      filename: '4th Unit, The (1988)(Data West)(Disk 1 of 2)(Disk A)-01.png',
      titleKey: '4th unit the 1988 data west disk 1 of 2 disk a',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Windows 3.x',
      imageType: 'Clear Logo',
      filename: 'Bad Mojo (1996)-01.png',
      titleKey: 'bad mojo 1996',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Windows 3.x',
      imageType: 'Clear Logo',
      filename: '3-D Ultra Pinball (1995)-01.png',
      titleKey: '3 d ultra pinball 1995',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Windows 3.x',
      imageType: 'Clear Logo',
      filename: 'Adventure of Hyperman, The (1995)-01.png',
      titleKey: 'adventure of hyperman the 1995',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Windows 3.x',
      imageType: 'Clear Logo',
      filename: 'After Dark 3.2 (1995)-01.png',
      titleKey: 'after dark 3 2 1995',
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
      imageType: 'Clear Logo',
      filename: 'Bad Cats (Williams 1989)-01.png',
      titleKey: 'bad cats',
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
      platform: 'Microsoft MSX',
      imageType: 'Video - Snap',
      filename: '1942 (Japan)-01.mp4',
      titleKey: '1942 japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Box - Front',
      filename: '1942 (Japan)-01.png',
      titleKey: '1942 japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Clear Logo',
      filename: '1942 (Japan)-01.png',
      titleKey: '1942 japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Video - Snap',
      filename: 'Antarctic Adventure-01.mp4',
      titleKey: 'antarctic adventure',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Box - Front',
      filename: 'Antarctic Adventure-01.jpg',
      titleKey: 'antarctic adventure',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Clear Logo',
      filename: 'Antarctic Adventure-01.png',
      titleKey: 'antarctic adventure',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Box - Front',
      filename: 'Chess Game, The-01.png',
      titleKey: 'chess game the',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX',
      imageType: 'Clear Logo',
      filename: 'B.C._s Quest for Tires-01.png',
      titleKey: 'b c s quest for tires',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Video - Snap',
      filename: '1942 (Japan)-01.mp4',
      titleKey: '1942 japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Clear Logo',
      filename: '1942 (Japan)-01.png',
      titleKey: '1942 japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Video - Snap',
      filename: 'Aleste (Japan)-01.mp4',
      titleKey: 'aleste japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Clear Logo',
      filename: 'Aleste (Japan)-01.png',
      titleKey: 'aleste japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Video - Snap',
      filename: 'Arkanoid II - Revenge of Doh (Japan)-01.mp4',
      titleKey: 'arkanoid ii revenge of doh japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Clear Logo',
      filename: 'Arkanoid II - Revenge of Doh (Japan)-01.png',
      titleKey: 'arkanoid ii revenge of doh japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2',
      imageType: 'Clear Logo',
      filename: 'Cockpit, The (Japan)-01.png',
      titleKey: 'cockpit the japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Video - Snap',
      filename: 'Space Manbow (Japan)-01.mp4',
      titleKey: 'space manbow japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Box - Front',
      filename: 'Space Manbow (1989) (Konami) (J)-01.png',
      titleKey: 'space manbow 1989 konami j',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Clear Logo',
      filename: 'Space Manbow (Japan)-01.png',
      titleKey: 'space manbow japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Clear Logo',
      filename: 'Gradius III Legends (Spain)-01.png',
      titleKey: 'gradius iii legends spain',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Video - Snap',
      filename: 'Arc (Netherlands)-01.mp4',
      titleKey: 'arc netherlands',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Clear Logo',
      filename: 'Arc (Netherlands)-01.png',
      titleKey: 'arc netherlands',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MSX2+',
      imageType: 'Video - Snap',
      filename: 'D.C. Connection (Japan)(Disk 1 of 3)-01.mp4',
      titleKey: 'd c connection japan disk 1 of 3',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Box - Front',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
      titleKey: 'akumajou dracula x chi no rondo japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Video - Snap',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.mp4',
      titleKey: 'akumajou dracula x chi no rondo japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Screenshot - Game Title',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
      titleKey: 'akumajou dracula x chi no rondo japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Disc',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
      titleKey: 'akumajou dracula x chi no rondo japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Clear Logo',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
      titleKey: 'akumajou dracula x chi no rondo japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Box - Front',
      filename: 'Gate of Thunder (Japan)-01.png',
      titleKey: 'gate of thunder japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Video - Snap',
      filename: 'Gate of Thunder (Japan)-01.mp4',
      titleKey: 'gate of thunder japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Clear Logo',
      filename: 'Gate of Thunder (Japan)-01.png',
      titleKey: 'gate of thunder japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Screenshot - Game Title',
      filename: 'R-Type Complete (Japan)-01.png',
      titleKey: 'r type complete japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Box - Front',
      filename: 'R-Type Complete (Japan)-01.png',
      titleKey: 'r type complete japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Disc',
      filename: 'Lords of Thunder (USA)-01.png',
      titleKey: 'lords of thunder usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'NEC TurboGrafx-CD',
      imageType: 'Box - Front',
      filename: 'Lords of Thunder (USA)-01.png',
      titleKey: 'lords of thunder usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Box - Front',
      filename: 'Sonic CD (USA)-01.png',
      titleKey: 'sonic cd usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Video - Snap',
      filename: 'Sonic CD (USA)-01.mp4',
      titleKey: 'sonic cd usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Screenshot - Game Title',
      filename: 'Sonic CD (USA)-01.png',
      titleKey: 'sonic cd usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Clear Logo',
      filename: 'Sonic CD (USA)-01.png',
      titleKey: 'sonic cd usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Video - Snap',
      filename: 'Batman Returns (Sega CD) (U)-01.mp4',
      titleKey: 'batman returns sega cd u',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Screenshot - Game Title',
      filename: 'Ecco the Dolphin (U)-01.png',
      titleKey: 'ecco the dolphin u',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Disc',
      filename: 'Iron Helix-01.png',
      titleKey: 'iron helix',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega CD',
      imageType: 'Box - Front',
      filename: 'Adventures of Batman & Robin, The (USA)-01.png',
      titleKey: 'adventures of batman robin the usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Box - Front',
      filename: 'NiGHTS into Dreams (USA)-01.png',
      titleKey: 'nights into dreams usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Video - Snap',
      filename: 'NiGHTS into Dreams (USA)-01.mp4',
      titleKey: 'nights into dreams usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Screenshot - Game Title',
      filename: 'NiGHTS into Dreams (USA)-01.png',
      titleKey: 'nights into dreams usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Clear Logo',
      filename: 'NiGHTS into Dreams (USA)-01.png',
      titleKey: 'nights into dreams usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Video - Snap',
      filename: 'Panzer Dragoon (USA)-01.mp4',
      titleKey: 'panzer dragoon usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Screenshot - Game Title',
      filename: 'Virtua Fighter 2 (USA)-01.png',
      titleKey: 'virtua fighter 2 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Box - Front',
      filename: 'Daytona USA (USA)-01.png',
      titleKey: 'daytona usa usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Saturn',
      imageType: 'Clear Logo',
      filename: 'Guardian Heroes (USA)-01.png',
      titleKey: 'guardian heroes usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Box - Front',
      filename: 'Halo 2 (USA)-01.png',
      titleKey: 'halo 2 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Video - Snap',
      filename: 'Halo 2 (USA)-01.mp4',
      titleKey: 'halo 2 usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Screenshot - Game Title',
      filename: 'Halo 2 (USA)-01.png',
      titleKey: 'halo 2 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Clear Logo',
      filename: 'Halo 2 (USA)-01.png',
      titleKey: 'halo 2 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Video - Snap',
      filename: 'Fable (USA)-01.mp4',
      titleKey: 'fable usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Screenshot - Game Title',
      filename: 'Ninja Gaiden (USA)-01.png',
      titleKey: 'ninja gaiden usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Box - Front',
      filename: 'Project Gotham Racing (USA)-01.png',
      titleKey: 'project gotham racing usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox',
      imageType: 'Clear Logo',
      filename: 'Halo - Combat Evolved (USA)-01.png',
      titleKey: 'halo combat evolved usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Box - Front',
      filename: 'Halo 3 (USA)-01.png',
      titleKey: 'halo 3 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Screenshot - Game Title',
      filename: 'Halo 3 (USA)-01.png',
      titleKey: 'halo 3 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Disc',
      filename: 'Halo 3 (USA)-01.png',
      titleKey: 'halo 3 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Clear Logo',
      filename: 'Halo 3 (USA)-01.png',
      titleKey: 'halo 3 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Screenshot - Game Title',
      filename: 'Halo_ Reach (USA)-01.png',
      titleKey: 'halo reach usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Disc',
      filename: 'Gears of War 3 (USA)-01.png',
      titleKey: 'gears of war 3 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Screenshot - Gameplay',
      filename: 'Red Dead Redemption (USA)-01.png',
      titleKey: 'red dead redemption usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Clear Logo',
      filename: 'Dante_s Inferno (USA)-01.png',
      titleKey: 'dante s inferno usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Box - Front',
      filename: 'Project Gotham Racing 4 (USA)-01.png',
      titleKey: 'project gotham racing 4 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft Xbox 360',
      imageType: 'Box - Front',
      filename: 'Fable II_ Platinum Hits (USA)-01.png',
      titleKey: 'fable ii platinum hits usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Box - Front',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png',
      titleKey: 'alex kidd in miracle world usa europe v1 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Video - Snap',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.mp4',
      titleKey: 'alex kidd in miracle world usa europe v1 1',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Screenshot - Game Title',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png',
      titleKey: 'alex kidd in miracle world usa europe v1 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Clear Logo',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png',
      titleKey: 'alex kidd in miracle world usa europe v1 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Video - Snap',
      filename: 'Phantasy Star (USA, Europe)-01.mp4',
      titleKey: 'phantasy star usa europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Clear Logo',
      filename: 'Phantasy Star (USA, Europe)-01.png',
      titleKey: 'phantasy star usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Screenshot - Game Title',
      filename: 'Wonder Boy III - The Dragon_s Trap (USA, Europe)-01.png',
      titleKey: 'wonder boy iii the dragon s trap usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Box - Front',
      filename: 'Wonder Boy III - The Dragon_s Trap (USA, Europe)-01.png',
      titleKey: 'wonder boy iii the dragon s trap usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Box - Front',
      filename: 'Addams Family, The (Europe)-01.png',
      titleKey: 'addams family the europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Master System',
      imageType: 'Clear Logo',
      filename: '20 em 1 (Brazil)-01.png',
      titleKey: '20 em 1 brazil',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Box - Front',
      filename: 'Sonic The Hedgehog (World) (v1.1)-01.png',
      titleKey: 'sonic the hedgehog world v1 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Video - Snap',
      filename: 'Sonic The Hedgehog (World) (v1.1)-01.mp4',
      titleKey: 'sonic the hedgehog world v1 1',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Clear Logo',
      filename: 'Sonic The Hedgehog (World) (v1.1)-01.png',
      titleKey: 'sonic the hedgehog world v1 1',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Box - Front',
      filename: 'Sonic The Hedgehog - Triple Trouble (USA, Europe)-01.png',
      titleKey: 'sonic the hedgehog triple trouble usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Video - Snap',
      filename: 'Shinobi (USA, Europe)-01.mp4',
      titleKey: 'shinobi usa europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Box - Front',
      filename: 'Addams Family, The (USA, Europe)-01.png',
      titleKey: 'addams family the usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Sega Game Gear',
      imageType: 'Clear Logo',
      filename: 'Sonic Chaos (USA, Europe)-01.png',
      titleKey: 'sonic chaos usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Box - Front',
      filename: 'Donkey Kong (USA, Europe)-01.png',
      titleKey: 'donkey kong usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Video - Snap',
      filename: 'Donkey Kong (USA, Europe)-01.mp4',
      titleKey: 'donkey kong usa europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Screenshot - Game Title',
      filename: 'Donkey Kong (USA, Europe)-01.png',
      titleKey: 'donkey kong usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Clear Logo',
      filename: 'Donkey Kong (USA, Europe)-01.png',
      titleKey: 'donkey kong usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Video - Snap',
      filename: 'Zaxxon (USA, Europe)-01.mp4',
      titleKey: 'zaxxon usa europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Clear Logo',
      filename: 'Zaxxon (USA, Europe)-01.png',
      titleKey: 'zaxxon usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Screenshot - Game Title',
      filename: 'Qbert (USA)-01.png',
      titleKey: 'qbert usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Cart - Front',
      filename: 'Venture (USA, Europe)-01.png',
      titleKey: 'venture usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Arcade - Marquee',
      filename: 'Venture (USA, Europe)-01.png',
      titleKey: 'venture usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'ColecoVision',
      imageType: 'Box - Front',
      filename: 'Dam Busters, The (USA, Europe)-01.png',
      titleKey: 'dam busters the usa europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Mattel Intellivision',
      imageType: 'Box - Front',
      filename: 'Astrosmash (World)-01.png',
      titleKey: 'astrosmash world',
    }),
    makeDeweyArtworkEntry({
      platform: 'Mattel Intellivision',
      imageType: 'Video - Snap',
      filename: 'Astrosmash (World)-01.mp4',
      titleKey: 'astrosmash world',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Mattel Intellivision',
      imageType: 'Clear Logo',
      filename: 'Astrosmash (World)-01.png',
      titleKey: 'astrosmash world',
    }),
    makeDeweyArtworkEntry({
      platform: 'Mattel Intellivision',
      imageType: 'Video - Snap',
      filename: 'Advanced D&D - Treasure of Tarmin (World)-01.mp4',
      titleKey: 'advanced d and d treasure of tarmin world',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Mattel Intellivision',
      imageType: 'Clear Logo',
      filename: 'B-17 Bomber (World)-01.png',
      titleKey: 'b 17 bomber world',
    }),
    makeDeweyArtworkEntry({
      platform: 'Mattel Intellivision',
      imageType: 'Box - Front',
      filename: 'Q-bert (World)-01.png',
      titleKey: 'q bert world',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Box - Front',
      filename: 'GunPey (Japan)-01.png',
      titleKey: 'gunpey japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Video - Snap',
      filename: 'GunPey (Japan)-01.mp4',
      titleKey: 'gunpey japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Screenshot - Game Title',
      filename: 'GunPey (Japan)-01.png',
      titleKey: 'gunpey japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Clear Logo',
      filename: 'GunPey (Japan)-01.png',
      titleKey: 'gunpey japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Video - Snap',
      filename: 'Kaze no Klonoa - Moonlight Museum (Japan)-01.mp4',
      titleKey: 'kaze no klonoa moonlight museum japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Screenshot - Game Title',
      filename: 'Rockman & Forte - Mirai Kara no Chousensha (Japan)-01.png',
      titleKey: 'rockman and forte mirai kara no chousensha japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Cart - Front',
      filename: 'Makaimura for WonderSwan (Japan)-01.png',
      titleKey: 'makaimura for wonderswan japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Arcade - Marquee',
      filename: 'Makaimura for WonderSwan (Japan)-01.png',
      titleKey: 'makaimura for wonderswan japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan',
      imageType: 'Clear Logo',
      filename: 'Chocobo no Fushigi na Dungeon for WonderSwan (Japan)-01.png',
      titleKey: 'chocobo no fushigi na dungeon for wonderswan japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Box - Front',
      filename: 'Final Fantasy (Japan)-01.png',
      titleKey: 'final fantasy japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Video - Snap',
      filename: 'Final Fantasy (Japan)-01.mp4',
      titleKey: 'final fantasy japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Screenshot - Game Title',
      filename: 'Final Fantasy (Japan)-01.png',
      titleKey: 'final fantasy japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Clear Logo',
      filename: 'Final Fantasy (Japan)-01.png',
      titleKey: 'final fantasy japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Video - Snap',
      filename: 'Dicing Knight. (Japan)-01.mp4',
      titleKey: 'dicing knight japan',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Screenshot - Game Title',
      filename: 'Golden Axe (Japan)-01.png',
      titleKey: 'golden axe japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Clear Logo',
      filename: 'Digital Monster Card Game - Ver. WonderSwan Color (Japan)-01.png',
      titleKey: 'digital monster card game ver wonderswan color japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Cart - Front',
      filename: 'Blue Wing Blitz (Japan)-01.png',
      titleKey: 'blue wing blitz japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'WonderSwan Color',
      imageType: 'Arcade - Marquee',
      filename: 'Blue Wing Blitz (Japan)-01.png',
      titleKey: 'blue wing blitz japan',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Box - Front',
      filename: 'Impossible Mission-01.png',
      titleKey: 'impossible mission',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Video - Snap',
      filename: 'Impossible Mission-01.mp4',
      titleKey: 'impossible mission',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Screenshot - Game Title',
      filename: 'Impossible Mission-01.png',
      titleKey: 'impossible mission',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Clear Logo',
      filename: 'Impossible Mission-01.png',
      titleKey: 'impossible mission',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Box - Front',
      filename: 'Boulder Dash-01.png',
      titleKey: 'boulder dash',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Screenshot - Game Title',
      filename: 'Boulder Dash-01.png',
      titleKey: 'boulder dash',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore 64',
      imageType: 'Clear Logo',
      filename: 'Boulder Dash-01.png',
      titleKey: 'boulder dash',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MS-DOS',
      imageType: 'Video - Snap',
      filename: '1000 Miglia (1992)-01.mp4',
      titleKey: '1000 miglia 1992',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MS-DOS',
      imageType: 'Clear Logo',
      filename: '1000 Miglia (1992)-01.png',
      titleKey: '1000 miglia 1992',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MS-DOS',
      imageType: 'Video - Snap',
      filename: '11th Hour, The (1995)-01.mp4',
      titleKey: '11th hour the 1995',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Microsoft MS-DOS',
      imageType: 'Clear Logo',
      filename: '11th Hour, The (1995)-01.png',
      titleKey: '11th hour the 1995',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga',
      imageType: 'Box - Front',
      filename: 'ShadowOfTheBeast_v2.1b_1357-01.png',
      titleKey: 'shadowofthebeast v2 1b 1357',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga',
      imageType: 'Box - Front',
      filename: 'Lemmings_v1.4_1Disk_0270-01.png',
      titleKey: 'lemmings v1 4 1disk 0270',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga',
      imageType: 'Video - Snap',
      filename: 'Lemmings-01.mp4',
      titleKey: 'lemmings',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga',
      imageType: 'Clear Logo',
      filename: 'Lemmings-01.png',
      titleKey: 'lemmings',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga',
      imageType: 'Box - Front',
      filename: 'CannonFodder_v1.0_0860-01.png',
      titleKey: 'cannonfodder v1 0 0860',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga CD32',
      imageType: 'Box - Front',
      filename: 'Lemmings-01.png',
      titleKey: 'lemmings',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga CD32',
      imageType: 'Box - Front',
      filename: 'Alien Breed 3D (Europe)-01.png',
      titleKey: 'alien breed 3d europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga CD32',
      imageType: 'Box - Front',
      filename: 'Cannon Fodder (Europe)-01.png',
      titleKey: 'cannon fodder europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga CD32',
      imageType: 'Video - Snap',
      filename: 'Cannon Fodder (Europe)-01.mp4',
      titleKey: 'cannon fodder europe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga CD32',
      imageType: 'Screenshot - Game Title',
      filename: 'Cannon Fodder (Europe)-01.png',
      titleKey: 'cannon fodder europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Commodore Amiga CD32',
      imageType: 'Clear Logo',
      filename: 'Cannon Fodder (Europe)-01.png',
      titleKey: 'cannon fodder europe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Box - Front',
      filename: '007 - GoldenEye (USA)-01.png',
      titleKey: '007 goldeneye usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Video - Snap',
      filename: '007 - GoldenEye (USA)-01.mp4',
      titleKey: '007 goldeneye usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Screenshot - Game Title',
      filename: '007 - GoldenEye (USA)-01.png',
      titleKey: '007 goldeneye usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Clear Logo',
      filename: '007 - GoldenEye (USA)-01.png',
      titleKey: '007 goldeneye usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Cart - Front',
      filename: '007 - GoldenEye (USA)-01.png',
      titleKey: '007 goldeneye usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Video - Snap',
      filename: 'Super Mario 64 (USA)-01.mp4',
      titleKey: 'super mario 64 usa',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Screenshot - Game Title',
      filename: 'Legend of Zelda, The - Ocarina of Time (USA) (Rev B)-01.png',
      titleKey: 'legend of zelda the ocarina of time usa rev b',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64',
      imageType: 'Clear Logo',
      filename: 'Mario Kart 64 (USA)-01.png',
      titleKey: 'mario kart 64 usa',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Box - Front',
      filename: 'New Super Mario Bros. (USA)-01.png',
      titleKey: 'new super mario bros',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Video - Snap',
      filename: 'New Super Mario Bros. (USA)-01.mp4',
      titleKey: 'new super mario bros',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Screenshot - Game Title',
      filename: 'New Super Mario Bros. (USA)-01.png',
      titleKey: 'new super mario bros',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Clear Logo',
      filename: 'New Super Mario Bros. (USA)-01.png',
      titleKey: 'new super mario bros',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Video - Snap',
      filename: 'Mario Kart DS-01.mp4',
      titleKey: 'mario kart ds',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Cart - Front',
      filename: 'Mario Kart DS-01.png',
      titleKey: 'mario kart ds',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Screenshot - Game Title',
      filename: 'Legend of Zelda, The - Phantom Hourglass (USA) (En,Fr,Es)-01.png',
      titleKey: 'legend of zelda phantom hourglass',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo DS',
      imageType: 'Clear Logo',
      filename: 'Pokemon Diamond (U)-01.png',
      titleKey: 'pokemon diamond',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Box - Front',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
      titleKey: 'legend of zelda breath of the wild',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Screenshot - Game Title',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
      titleKey: 'legend of zelda breath of the wild',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Screenshot - Gameplay',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
      titleKey: 'legend of zelda breath of the wild',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Cart - Front',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
      titleKey: 'legend of zelda breath of the wild',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Clear Logo',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
      titleKey: 'legend of zelda breath of the wild',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Screenshot - Game Title',
      filename: 'Super Mario Odyssey (USA)-01.png',
      titleKey: 'super mario odyssey',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Screenshot - Gameplay',
      filename: 'Mario Kart 8 Deluxe (USA)-01.png',
      titleKey: 'mario kart 8 deluxe',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Cart - Front',
      filename: 'Animal Crossing_ New Horizons (USA)-01.png',
      titleKey: 'animal crossing new horizons',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Box - Front',
      filename: 'Metroid Dread (USA)-01.png',
      titleKey: 'metroid dread',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Clear Logo',
      filename: 'Axiom Verge (USA)-01.png',
      titleKey: 'axiom verge',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Switch',
      imageType: 'Fanart - Background',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.jpg',
      titleKey: 'legend of zelda breath of the wild',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Box - Front',
      filename: 'Wii Sports (USA)-01.png',
      titleKey: 'wii sports',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Video - Snap',
      filename: 'Wii Sports (USA)-01.mp4',
      titleKey: 'wii sports',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Screenshot - Game Title',
      filename: 'Wii Sports (USA)-01.png',
      titleKey: 'wii sports',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Disc',
      filename: 'Wii Sports (USA)-01.png',
      titleKey: 'wii sports',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Clear Logo',
      filename: 'Wii Sports (USA)-01.png',
      titleKey: 'wii sports',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Video - Snap',
      filename: 'Super Mario Galaxy (USA)-01.mp4',
      titleKey: 'super mario galaxy',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Screenshot - Game Title',
      filename: 'Legend of Zelda, The - Twilight Princess (USA)-01.png',
      titleKey: 'legend of zelda twilight princess',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii',
      imageType: 'Disc',
      filename: 'Metroid Prime Trilogy (USA)-01.png',
      titleKey: 'metroid prime trilogy',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Box - Front',
      filename: 'World of Goo (USA)-01.png',
      titleKey: 'world of goo',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Video - Snap',
      filename: 'World of Goo (USA)-01.mp4',
      titleKey: 'world of goo',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Clear Logo',
      filename: 'World of Goo (USA)-01.png',
      titleKey: 'world of goo',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Video - Snap',
      filename: 'Alien Crush Returns (USA)-01.mp4',
      titleKey: 'alien crush returns',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Box - Front',
      filename: 'Adventure Island - The Beginning (USA)-01.png',
      titleKey: 'adventure island the beginning',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Clear Logo',
      filename: '2 Fast 4 Gnomz (USA)-01.png',
      titleKey: '2 fast 4 gnomz',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo WiiWare',
      imageType: 'Box - Front',
      filename: 'Castlevania - The Adventure Re Birth (USA)-01.png',
      titleKey: 'castlevania the adventure rebirth',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U Ware',
      imageType: 'Clear Logo',
      filename: 'Axiom Verge-01.png',
      titleKey: 'axiom verge',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U Ware',
      imageType: 'Clear Logo',
      filename: '1001 Spikes-01.png',
      titleKey: '1001 spikes',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U Ware',
      imageType: 'Clear Logo',
      filename: '140-01.png',
      titleKey: '140',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U Ware',
      imageType: 'Clear Logo',
      filename: '6180 The Moon-01.png',
      titleKey: '6180 the moon',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U Ware',
      imageType: 'Clear Logo',
      filename: '3Souls-01.png',
      titleKey: '3souls',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U Ware',
      imageType: 'Fanart - Background',
      filename: 'Empty_Genre_List-01.png',
      titleKey: 'empty genre list',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Video - Snap',
      filename: 'Earthbound (VC-SNES)-01.mp4',
      titleKey: 'earthbound vc snes',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Clear Logo',
      filename: 'Earthbound (VC-SNES)-01.png',
      titleKey: 'earthbound vc snes',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Video - Snap',
      filename: 'Donkey Kong 64 (VC-N64)-01.mp4',
      titleKey: 'donkey kong 64 vc n64',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Clear Logo',
      filename: 'Donkey Kong 64 (VC-N64)-01.png',
      titleKey: 'donkey kong 64 vc n64',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Video - Snap',
      filename: 'Mario Kart DS (VC-DS)-01.mp4',
      titleKey: 'mario kart ds',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Clear Logo',
      filename: 'Mario Kart DS (VC-DS)-01.png',
      titleKey: 'mario kart ds',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Clear Logo',
      filename: 'Adventures of Bayou Billy, The (VC-NES)-01.png',
      titleKey: 'adventures of bayou billy the vc nes',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Video - Snap',
      filename: 'Balloon Fight (VC-NES)-01.mp4',
      titleKey: 'balloon fight vc nes',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U VC',
      imageType: 'Clear Logo',
      filename: 'Balloon Fight (VC-NES)-01.png',
      titleKey: 'balloon fight vc nes',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Wii U',
      imageType: 'Box - Front',
      filename: 'Mario Kart 8-01.png',
      titleKey: 'mario kart 8',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Box - Front',
      filename: 'Pokemon - Crystal Version (USA, Europe) (Rev A)-01.png',
      titleKey: 'pokemon crystal',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Video - Snap',
      filename: 'Pokemon_ Crystal Version-01.mp4',
      titleKey: 'pokemon crystal',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Screenshot - Game Title',
      filename: 'Pokemon_ Crystal Version-01.png',
      titleKey: 'pokemon crystal',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Clear Logo',
      filename: 'Pokemon - Crystal Version (USA, Europe) (Rev A)-01.png',
      titleKey: 'pokemon crystal',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Video - Snap',
      filename: 'Super Mario Bros. Deluxe-01.mp4',
      titleKey: 'super mario bros deluxe',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Screenshot - Game Title',
      filename: 'Tetris DX-01.png',
      titleKey: 'tetris dx',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Cart - Front',
      filename: 'Wario Land 3-01.png',
      titleKey: 'wario land 3',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo Game Boy Color',
      imageType: 'Screenshot - Gameplay',
      filename: 'The Legend of Zelda_ Oracle of Ages-01.png',
      titleKey: 'the legend of zelda oracle of ages',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Box - Front',
      filename: 'F-Zero X Expansion Kit-01.png',
      titleKey: 'f zero x expansion kit',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Video - Snap',
      filename: 'F-Zero X Expansion Kit-01.mp4',
      titleKey: 'f zero x expansion kit',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Clear Logo',
      filename: 'F-Zero X Expansion Kit-01.png',
      titleKey: 'f zero x expansion kit',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Video - Snap',
      filename: 'Mario Artist Paint Studio-01.mp4',
      titleKey: 'mario artist paint studio',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Clear Logo',
      filename: 'Sim City 64-01.png',
      titleKey: 'sim city 64',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Box - Front',
      filename: 'Kyojin no Doshin-01.png',
      titleKey: 'kyojin no doshin',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Box - Front',
      filename: 'RandnetDD Disk-01.png',
      titleKey: 'randnetdd disk',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Video - Snap',
      filename: 'RandnetDD Disk-01.mp4',
      titleKey: 'randnetdd disk',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Nintendo 64 DD',
      imageType: 'Clear Logo',
      filename: 'RandnetDD Disk-01.png',
      titleKey: 'randnetdd disk',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Box - Front',
      filename: 'Alien vs Predator (USA)-01.png',
      titleKey: 'alien vs predator',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Video - Snap',
      filename: 'Alien vs Predator (USA)-01.mp4',
      titleKey: 'alien vs predator',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Screenshot - Game Title',
      filename: 'Alien vs Predator (USA)-01.png',
      titleKey: 'alien vs predator',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Clear Logo',
      filename: 'Alien vs Predator (USA)-01.png',
      titleKey: 'alien vs predator',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Video - Snap',
      filename: 'Tempest 2000 (USA)-01.mp4',
      titleKey: 'tempest 2000',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Screenshot - Game Title',
      filename: 'Rayman (USA)-01.png',
      titleKey: 'rayman',
    }),
    makeDeweyArtworkEntry({
      platform: 'Atari Jaguar',
      imageType: 'Cart - Front',
      filename: 'Doom (USA)-01.png',
      titleKey: 'doom',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Box - Front',
      filename: 'Alone in the Dark (USA)-01.png',
      titleKey: 'alone in the dark',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Video - Snap',
      filename: 'Alone in the Dark (USA)-01.mp4',
      titleKey: 'alone in the dark',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Clear Logo',
      filename: 'Alone in the Dark (USA)-01.png',
      titleKey: 'alone in the dark',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Video - Snap',
      filename: 'Road Rash (USA)-01.mp4',
      titleKey: 'road rash',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Clear Logo',
      filename: 'Gex (USA)-01.png',
      titleKey: 'gex',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Box - Front',
      filename: 'BattleSport (USA)-01.png',
      titleKey: 'battlesport',
    }),
    makeDeweyArtworkEntry({
      platform: 'Panasonic 3DO',
      imageType: 'Box - Front',
      filename: 'Brain Dead 13 Starring Fritz (USA) (Disc 1 of 2)-01.png',
      titleKey: 'brain dead 13 starring fritz',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Video - Snap',
      filename: 'Dungeons of Daggorath (Tandy)-01.mp4',
      titleKey: 'dungeons of daggorath',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Screenshot - Game Title',
      filename: 'Dungeons of Daggorath (1982) (26-3093) (Tandy)-01.jpg',
      titleKey: 'dungeons of daggorath',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Clear Logo',
      filename: 'Dungeons of Daggorath (Tandy)-01.png',
      titleKey: 'dungeons of daggorath',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Video - Snap',
      filename: 'Frogger (The Cornsoft Group)-01.mp4',
      titleKey: 'frogger',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Video - Snap',
      filename: 'Megabug (Tandy)-01.mp4',
      titleKey: 'megabug',
      mediaKind: 'video',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Screenshot - Game Title',
      filename: 'Mega-Bug (1982) (26-3076) (Tandy)-01.jpg',
      titleKey: 'mega bug',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Clear Logo',
      filename: 'Zaxxon (Datasoft )-01.png',
      titleKey: 'zaxxon',
    }),
    makeDeweyArtworkEntry({
      platform: 'Tandy TRS-80 Color Computer',
      imageType: 'Clear Logo',
      filename: 'Black Sanctum, The (Mark Data Products)-01.png',
      titleKey: 'black sanctum the',
    }),
    makeDeweyArtworkEntry({
      platform: 'Arcade MAME',
      imageType: 'Arcade - Marquee',
      filename: 'NES-01.png',
      titleKey: 'nes',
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
      platform: 'Sega Genesis',
      imageType: 'Box - Front',
      filename: 'Streets of Rage 2-01.png',
      titleKey: 'streets of rage 2',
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
      filename: 'Altered Beast-01.png',
      titleKey: 'altered beast',
    }),
  ];
  fs.writeFileSync(process.env.DEWEY_IMAGE_INDEX_PATH, JSON.stringify({
    manifest: { version: 4, built_at: new Date().toISOString(), entry_count: artworkEntries.length },
    entries: artworkEntries,
  }), 'utf-8');
  fs.mkdirSync(path.dirname(process.env.DEWEY_KNOWLEDGE_INDEX_PATH), { recursive: true });
  fs.writeFileSync(process.env.DEWEY_KNOWLEDGE_INDEX_PATH, JSON.stringify({
    schemaVersion: 1,
    games: [
      knowledgeGame({
        title: 'Metal Gear Solid',
        notes: 'Dewey KB fixture for a PS1 stealth action game.',
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation/Video - Snap/Metal Gear Solid-01.mp4'],
      }),
      knowledgeGame({
        title: 'Final Fantasy VII',
        releaseYear: '1997',
        notes: 'Dewey KB fixture for a PS1 role-playing game with disc artwork.',
        imageTypes: ['Box - Front', 'Disc'],
      }),
      knowledgeGame({ title: 'Xenogears', releaseYear: '1998' }),
      knowledgeGame({
        title: 'Final Fantasy X',
        platform: 'Sony Playstation 2',
        releaseYear: '2001',
        notes: 'Dewey KB fixture for a PS2 role-playing game with disc artwork and no local video.',
        imageTypes: ['Box - Front', 'Disc'],
      }),
      knowledgeGame({
        title: 'Metal Gear Solid 2',
        platform: 'Sony Playstation 2',
        releaseYear: '2001',
        notes: 'Dewey KB fixture for a PS2 stealth action game with sparse video coverage.',
        imageTypes: ['Box - Front', 'Disc'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 2/Video - Snap/Metal Gear Solid 2-01.mp4'],
      }),
      knowledgeGame({ title: 'God of War', platform: 'Sony Playstation 2', releaseYear: '2005' }),
      knowledgeGame({ title: 'Gran Turismo 3', platform: 'Sony Playstation 2', releaseYear: '2001' }),
      knowledgeGame({
        title: 'Batman: Arkham Asylum',
        platform: 'Sony Playstation 3',
        releaseYear: '2009',
        notes: 'Dewey KB fixture for a PS3 action game with local artwork and video.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/Batman Arkham Asylum-01.mp4'],
      }),
      knowledgeGame({
        title: 'God of War III',
        platform: 'Sony Playstation 3',
        releaseYear: '2010',
        notes: 'Dewey KB fixture for an installed PS3 action game with local disc art.',
        imageTypes: ['Box - Front', 'Disc'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/God of War III-01.mp4'],
      }),
      knowledgeGame({
        title: 'Grand Theft Auto V',
        platform: 'Sony Playstation 3',
        releaseYear: '2013',
        notes: 'Dewey KB fixture for a PS3 open-world game with local artwork and video.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/Grand Theft Auto V-01.mp4'],
      }),
      knowledgeGame({
        title: 'NBA Jam',
        platform: 'Sony Playstation 3',
        releaseYear: '2010',
        imageTypes: ['Box - Front', 'Disc'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/NBA Jam-01.mp4'],
      }),
      knowledgeGame({
        title: 'Ridge Racer 7',
        platform: 'Sony Playstation 3',
        releaseYear: '2006',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Sony Playstation 3/Video - Snap/Ridge Racer 7-01.mp4'],
      }),
      knowledgeGame({
        title: 'Mario Kart 8',
        platform: 'Nintendo Wii U',
        releaseYear: '2014',
        notes: 'Dewey KB fixture for an installed Wii U racing game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'The Legend of Zelda: Breath of the Wild',
        platform: 'Nintendo Wii U',
        releaseYear: '2017',
        notes: 'Dewey KB fixture for an installed Wii U adventure game.',
        imageTypes: ['Box - Front'],
      }),
      knowledgeGame({
        title: 'Metroid Prime',
        platform: 'Nintendo GameCube',
        releaseYear: '2002',
        notes: 'Dewey KB fixture for a GameCube first-person adventure with local Dewey artwork.',
        imageTypes: ['Box - Front'],
        videos: ['Dewey Images Artwork for Arcade Assistant General Questions/Nintendo GameCube/Video - Snap/Metroid Prime-01.mp4'],
      }),
    ],
  }), 'utf-8');

  makePlatformXml();
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sony Playstation.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
</LaunchBox>`);
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sony Playstation 2.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Sony Playstation 3.xml'), `<?xml version="1.0" encoding="utf-8"?>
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
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Box - Front', 'Local Alternate Game-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Street Fighter-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Street Fighter II_ The World Warrior-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Control Panel', 'Street Fighter II_ The World Warrior-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Vs. Super Mario Bros.-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Robotron_ 2084-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Galaga-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Run and Gun-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'NBA Jam-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Arcade MAME', 'Arcade - Cabinet', 'Rampage-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Arcade MAME', 'Robotron_ 2084-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Pac-Man-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Pac-Man-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Pac-Man.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Space Invaders-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Space Invaders-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Space Invaders.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Asteroids-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Asteroids-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Asteroids.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Adventure-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Adventure-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Adventure.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 2600', 'Box - Front', 'Donkey Kong-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 2600', 'Donkey Kong-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 2600', 'Donkey Kong.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Galaga-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Galaga-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Galaga.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Food Fight-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Food Fight-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Food Fight.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Robotron_ 2084-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Robotron_ 2084-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Robotron_ 2084.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Donkey Kong-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Donkey Kong-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari 7800', 'Donkey Kong.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Super Huey UH-1X-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari 7800', 'Super Huey UH-1X-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'California Games-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'California Games-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'California Games.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Blue Lightning-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Blue Lightning-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'Blue Lightning.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Rampage-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Rampage-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'Rampage.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Klax-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Klax-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Atari Lynx', 'Klax.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Double Dragon-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Double Dragon-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'Raiden-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'Raiden-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari Lynx', 'Box - Front', 'NFL Football-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Atari Lynx', 'NFL Football-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Super Mario Bros.-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Super Mario Bros.-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Super Mario Bros..pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Pac-Man-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Pac-Man-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Pac-Man.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Super Mario Bros. 3-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Super Mario Bros. 3-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Super Mario Bros. 3.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'The Legend of Zelda-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'The Legend of Zelda-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'The Legend of Zelda.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Stadium Events-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Stadium Events-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Stadium Events.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Little Samson-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Little Samson-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Little Samson.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Panic Restaurant-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Panic Restaurant-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'Panic Restaurant.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'Cheetahmen II-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'Cheetahmen II-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Entertainment System', 'Box - Front', 'DuckTales-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Entertainment System', 'DuckTales-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Entertainment System', 'DuckTales.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'Super Mario World-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Super Nintendo Entertainment System', 'Super Mario World-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Super Nintendo Entertainment System', 'Super Mario World.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'Super Metroid-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Super Nintendo Entertainment System', 'Super Metroid-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Super Nintendo Entertainment System', 'Super Metroid.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Super Nintendo Entertainment System', 'Box - Front', 'NBA Jam-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Super Nintendo Entertainment System', 'NBA Jam-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Super Nintendo Entertainment System', 'NBA Jam.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Atari 7800', 'Box - Front', 'Robotron 2084-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony PSP Minis', 'Screenshot - Gameplay', 'History_ Ice Road Truckers-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Sonic the Hedgehog-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Genesis', 'Sonic the Hedgehog 2.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Streets of Rage 2-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Streets of Rage 2-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Genesis', 'Streets of Rage 2.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Mortal Kombat-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Mortal Kombat-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'NBA Jam-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'NBA Jam-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Phantasy Star IV-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Phantasy Star IV-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Genesis', 'Phantasy Star IV.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Genesis', 'Box - Front', 'Shinobi III_ Return of the Ninja Master-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Shinobi III_ Return of the Ninja Master-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Wii U', 'Box - Front', 'Mario Kart 8-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Wii U', 'Mario Kart 8-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Wii U', 'Box - Front', 'The Legend of Zelda_ Breath of the Wild-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Wii U', 'The Legend of Zelda_ Breath of the Wild-01.mp4'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Golden Axe-01.mp4'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Genesis', 'Altered Beast-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Naomi', 'Arcade - Cabinet', 'Crazy Taxi-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Naomi', 'crzytaxi.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Crazy Taxi-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Dreamcast', 'Crazy Taxi-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Crazy Taxi.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Sonic Adventure-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Dreamcast', 'Sonic Adventure-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Sonic Adventure.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Soulcalibur-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sega Dreamcast', 'Soulcalibur-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Soulcalibur.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sega Dreamcast', 'Box - Front', 'Jet Set Radio-01.png'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sega Dreamcast', 'Jet Set Radio.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo GameCube', 'Box - Front', 'Mario Kart_ Double Dash!!-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo GameCube', 'Mario Kart_ Double Dash!!-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo GameCube', 'Mario Kart_ Double Dash!!.pdf'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo GameCube', 'Box - Front', 'Metroid Prime-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo GameCube', 'Video - Snap', 'Metroid Prime-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Box - Front', 'The Last Ninja-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Video - Snap', 'The Last Ninja-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Screenshot - Game Title', 'The Last Ninja-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Clear Logo', 'The Last Ninja-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Box - Front', 'Impossible Mission-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Video - Snap', 'Impossible Mission-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Screenshot - Game Title', 'Impossible Mission-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Clear Logo', 'Impossible Mission-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Box - Front', 'Boulder Dash-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Screenshot - Game Title', 'Boulder Dash-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore 64', 'Clear Logo', 'Boulder Dash-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MS-DOS', 'Video - Snap', '1000 Miglia (1992)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MS-DOS', 'Clear Logo', '1000 Miglia (1992)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MS-DOS', 'Video - Snap', '11th Hour, The (1995)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MS-DOS', 'Clear Logo', '11th Hour, The (1995)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Box - Front', 'The Last Ninja-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Screenshot - Game Title', 'The Last Ninja-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Box - Front', '1943 - The Battle of Midway-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Screenshot - Gameplay', '1943 - The Battle of Midway-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Video - Snap', '1943 - The Battle of Midway-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Screenshot - Game Title', '1943 - The Battle of Midway-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Clear Logo', '1943 - The Battle of Midway-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Screenshot - Game Title', 'Addams Family, The-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Clear Logo', 'Addams Family, The-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Screenshot - Gameplay', 'Alien Storm-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Clear Logo', 'Alien Storm-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Screenshot - Gameplay', '221b Baker Street-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari ST', 'Clear Logo', '221b Baker Street-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Box - Front', 'Karateka (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Clear Logo', 'Karateka-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Box - Front', "Bard's Tale, The (USA) (Disk 1)-01.png"));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Clear Logo', "Bard's Tale, The-01.png"));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Box - Front', '221b Baker Street (USA) (Disk 1 Side A)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Clear Logo', '221b Baker Street-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Box - Front', 'Prince of Persia (USA) (Disk 1)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Apple II', 'Clear Logo', 'Prince of Persia-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Box - Front', 'Knight Lore (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Video - Snap', 'Knight Lore (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Screenshot - Gameplay', 'Knight Lore (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Clear Logo', 'Knight Lore (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Box - Front', '1942 (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Video - Snap', '1942 (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Box - Front', 'AbadiaDelCrimenLa-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Screenshot - Game Title', 'AbadiaDelCrimenLa-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Clear Logo', 'AbadiaDelCrimenLa-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Box - Front', 'Bubble Bobble (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Video - Snap', 'Bubble Bobble (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Screenshot - Game Title', 'BubbleBobble-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sinclair ZX Spectrum', 'Clear Logo', 'Bubble Bobble (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Box - Front', '1942 (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Video - Snap', '1942 (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Clear Logo', '1942 (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Box - Front', 'Addams Family, The (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Video - Snap', 'Addams Family, The (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Clear Logo', 'Addams Family, The (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Box - Front', '3D Snooker (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Video - Snap', '3D Snooker (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Amstrad CPC', 'Clear Logo', '3D Snooker (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Video - Snap', 'Akumajou Dracula (1993)(Konami)(Hdf)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Box - Front', 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Screenshot - Game Title', 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Clear Logo', 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Video - Snap', 'A-Jax (1989)(Craig)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Box - Front', 'A-Jax (1989)(Konami)(Hdf)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Screenshot - Game Title', 'Afterburner II (1989)(Dempa)(Disk 1 of 2)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sharp X68000', 'Box - Front', '4th Unit, The (1988)(Data West)(Disk 1 of 2)(Disk A)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Windows 3.x', 'Clear Logo', 'Bad Mojo (1996)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Windows 3.x', 'Clear Logo', '3-D Ultra Pinball (1995)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Windows 3.x', 'Clear Logo', 'Adventure of Hyperman, The (1995)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Windows 3.x', 'Clear Logo', 'After Dark 3.2 (1995)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Box - Front', 'Black Pyramid (Bally 1984)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Video - Snap', 'Black Pyramid (Bally 1984)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Clear Logo', 'Black Pyramid (Bally 1984)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Video - Snap', 'Bad Cats (Williams 1989)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Clear Logo', 'Bad Cats (Williams 1989)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Future Pinball', 'Box - Front', 'Bubble Bobble-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Box - Front', 'baldurs gate-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Screenshot - Gameplay', 'baldurs gate-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Clear Logo', 'Baldurs_Gate_Enhanced_Edition-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Screenshot - Gameplay', 'arcanum-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'GOG.com', 'Clear Logo', 'Beneath_A_Steel_Sky-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Video - Snap', '10th Frame-01.flv'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Clear Logo', '10th Frame-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Clear Logo', 'Abuse-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'DOS Box', 'Video - Snap', 'Aladdin-01.flv'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Box - Front', 'Ben10-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Screenshot - Gameplay', 'Batman_ Arkham Asylum GOTY Edition-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Screenshot - Game Title', 'Batman_ Arkham Knight-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Windows', 'Clear Logo', 'Akimbot-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Box - Front', 'Devil May Cry 4-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Screenshot - Gameplay', 'GRID-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Video - Snap', 'Abobos Big Adventure-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Screenshot - Game Title', '007-Quantum-of-Solace-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'PC GAMES', 'Clear Logo', "Assassin's Creed-01.png"));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Box - Front', 'Blade Arcus from Shining-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Video - Snap', 'BattleFantasia-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Arcade - Cabinet', 'Aliens_ Armageddon-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Arcade - Marquee', 'Alpine Racer-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'teknoparrot', 'Clear Logo', 'Ballistics-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Video - Snap', 'A Tale of Vengeance-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Clear Logo', 'A Tale of Vengeance-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Video - Snap', 'Avengers - United Battle Force-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Clear Logo', 'Battle Toads-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'OpenBOR', 'Video - Snap', 'X-Men-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', '9 - The Dark Side of Notre Dame-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', 'Abyss - The Wraiths of Eden-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', 'Aloha Solitaire-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Big Fish Games', 'Clear Logo', 'Awakening - The Dreamless Castle-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Video - Snap', '1942 (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Box - Front', '1942 (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Clear Logo', '1942 (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Video - Snap', 'Antarctic Adventure-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Box - Front', 'Antarctic Adventure-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Clear Logo', 'Antarctic Adventure-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Box - Front', 'Chess Game, The-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX', 'Clear Logo', 'B.C._s Quest for Tires-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Video - Snap', '1942 (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Clear Logo', '1942 (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Video - Snap', 'Aleste (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Clear Logo', 'Aleste (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Video - Snap', 'Arkanoid II - Revenge of Doh (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Clear Logo', 'Arkanoid II - Revenge of Doh (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2', 'Clear Logo', 'Cockpit, The (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Video - Snap', 'Space Manbow (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Box - Front', 'Space Manbow (1989) (Konami) (J)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Clear Logo', 'Space Manbow (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Clear Logo', 'Gradius III Legends (Spain)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Video - Snap', 'Arc (Netherlands)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Clear Logo', 'Arc (Netherlands)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft MSX2+', 'Video - Snap', 'D.C. Connection (Japan)(Disk 1 of 3)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Box - Front', 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Video - Snap', 'Akumajou Dracula X - Chi no Rondo (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Screenshot - Game Title', 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Disc', 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Clear Logo', 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Box - Front', 'Gate of Thunder (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Video - Snap', 'Gate of Thunder (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Clear Logo', 'Gate of Thunder (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Box - Front', 'R-Type Complete (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Screenshot - Game Title', 'R-Type Complete (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Box - Front', 'Lords of Thunder (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'NEC TurboGrafx-CD', 'Disc', 'Lords of Thunder (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Box - Front', '007 - GoldenEye (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Video - Snap', '007 - GoldenEye (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Screenshot - Game Title', '007 - GoldenEye (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Clear Logo', '007 - GoldenEye (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Cart - Front', '007 - GoldenEye (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Video - Snap', 'Super Mario 64 (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Screenshot - Game Title', 'Legend of Zelda, The - Ocarina of Time (USA) (Rev B)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64', 'Clear Logo', 'Mario Kart 64 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Box - Front', 'New Super Mario Bros. (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Video - Snap', 'New Super Mario Bros. (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Screenshot - Game Title', 'New Super Mario Bros. (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Clear Logo', 'New Super Mario Bros. (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Video - Snap', 'Mario Kart DS-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Cart - Front', 'Mario Kart DS-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Screenshot - Game Title', 'Legend of Zelda, The - Phantom Hourglass (USA) (En,Fr,Es)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo DS', 'Clear Logo', 'Pokemon Diamond (U)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Box - Front', 'The Legend of Zelda_ Breath of the Wild (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Screenshot - Game Title', 'The Legend of Zelda_ Breath of the Wild (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Screenshot - Gameplay', 'The Legend of Zelda_ Breath of the Wild (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Cart - Front', 'The Legend of Zelda_ Breath of the Wild (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Clear Logo', 'The Legend of Zelda_ Breath of the Wild (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Screenshot - Game Title', 'Super Mario Odyssey (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Screenshot - Gameplay', 'Mario Kart 8 Deluxe (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Cart - Front', 'Animal Crossing_ New Horizons (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Box - Front', 'Metroid Dread (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Clear Logo', 'Axiom Verge (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Switch', 'Fanart - Background', 'The Legend of Zelda_ Breath of the Wild (USA)-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Box - Front', 'Wii Sports (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Video - Snap', 'Wii Sports (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Screenshot - Game Title', 'Wii Sports (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Disc', 'Wii Sports (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Clear Logo', 'Wii Sports (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Video - Snap', 'Super Mario Galaxy (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Screenshot - Game Title', 'Legend of Zelda, The - Twilight Princess (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii', 'Disc', 'Metroid Prime Trilogy (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Box - Front', 'World of Goo (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Video - Snap', 'World of Goo (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Clear Logo', 'World of Goo (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Video - Snap', 'Alien Crush Returns (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Box - Front', 'Adventure Island - The Beginning (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Clear Logo', '2 Fast 4 Gnomz (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo WiiWare', 'Box - Front', 'Castlevania - The Adventure Re Birth (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U Ware', 'Clear Logo', 'Axiom Verge-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U Ware', 'Clear Logo', '1001 Spikes-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U Ware', 'Clear Logo', '140-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U Ware', 'Clear Logo', '6180 The Moon-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U Ware', 'Clear Logo', '3Souls-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U Ware', 'Fanart - Background', 'Empty_Genre_List-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Video - Snap', 'Earthbound (VC-SNES)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Clear Logo', 'Earthbound (VC-SNES)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Video - Snap', 'Donkey Kong 64 (VC-N64)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Clear Logo', 'Donkey Kong 64 (VC-N64)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Video - Snap', 'Mario Kart DS (VC-DS)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Clear Logo', 'Mario Kart DS (VC-DS)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Clear Logo', 'Adventures of Bayou Billy, The (VC-NES)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Video - Snap', 'Balloon Fight (VC-NES)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U VC', 'Clear Logo', 'Balloon Fight (VC-NES)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Wii U', 'Box - Front', 'Mario Kart 8-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Box - Front', 'Pokemon - Crystal Version (USA, Europe) (Rev A)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Video - Snap', 'Pokemon_ Crystal Version-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Screenshot - Game Title', 'Pokemon_ Crystal Version-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Clear Logo', 'Pokemon - Crystal Version (USA, Europe) (Rev A)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Video - Snap', 'Super Mario Bros. Deluxe-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Screenshot - Game Title', 'Tetris DX-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Cart - Front', 'Wario Land 3-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo Game Boy Color', 'Screenshot - Gameplay', 'The Legend of Zelda_ Oracle of Ages-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Box - Front', 'F-Zero X Expansion Kit-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Video - Snap', 'F-Zero X Expansion Kit-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Clear Logo', 'F-Zero X Expansion Kit-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Video - Snap', 'Mario Artist Paint Studio-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Clear Logo', 'Sim City 64-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Box - Front', 'Kyojin no Doshin-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Box - Front', 'RandnetDD Disk-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Video - Snap', 'RandnetDD Disk-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Nintendo 64 DD', 'Clear Logo', 'RandnetDD Disk-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Box - Front', 'Sonic CD (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Video - Snap', 'Sonic CD (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Screenshot - Game Title', 'Sonic CD (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Clear Logo', 'Sonic CD (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Video - Snap', 'Batman Returns (Sega CD) (U)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Screenshot - Game Title', 'Ecco the Dolphin (U)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Disc', 'Iron Helix-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega CD', 'Box - Front', 'Adventures of Batman & Robin, The (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Box - Front', 'NiGHTS into Dreams (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Video - Snap', 'NiGHTS into Dreams (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Screenshot - Game Title', 'NiGHTS into Dreams (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Clear Logo', 'NiGHTS into Dreams (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Video - Snap', 'Panzer Dragoon (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Screenshot - Game Title', 'Virtua Fighter 2 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Box - Front', 'Daytona USA (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Saturn', 'Clear Logo', 'Guardian Heroes (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Box - Front', 'Alien vs Predator (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Video - Snap', 'Alien vs Predator (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Screenshot - Game Title', 'Alien vs Predator (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Clear Logo', 'Alien vs Predator (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Video - Snap', 'Tempest 2000 (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Screenshot - Game Title', 'Rayman (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Atari Jaguar', 'Cart - Front', 'Doom (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Box - Front', 'Alone in the Dark (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Video - Snap', 'Alone in the Dark (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Clear Logo', 'Alone in the Dark (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Video - Snap', 'Road Rash (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Clear Logo', 'Gex (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Box - Front', 'BattleSport (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Panasonic 3DO', 'Box - Front', 'Brain Dead 13 Starring Fritz (USA) (Disc 1 of 2)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Video - Snap', 'Dungeons of Daggorath (Tandy)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Screenshot - Game Title', 'Dungeons of Daggorath (1982) (26-3093) (Tandy)-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Clear Logo', 'Dungeons of Daggorath (Tandy)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Video - Snap', 'Frogger (The Cornsoft Group)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Video - Snap', 'Megabug (Tandy)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Screenshot - Game Title', 'Mega-Bug (1982) (26-3076) (Tandy)-01.jpg'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Clear Logo', 'Zaxxon (Datasoft )-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Tandy TRS-80 Color Computer', 'Clear Logo', 'Black Sanctum, The (Mark Data Products)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Box - Front', 'Halo 2 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Video - Snap', 'Halo 2 (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Screenshot - Game Title', 'Halo 2 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Clear Logo', 'Halo 2 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Video - Snap', 'Fable (USA)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Screenshot - Game Title', 'Ninja Gaiden (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Box - Front', 'Project Gotham Racing (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox', 'Clear Logo', 'Halo - Combat Evolved (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Box - Front', 'Halo 3 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Screenshot - Game Title', 'Halo 3 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Disc', 'Halo 3 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Clear Logo', 'Halo 3 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Screenshot - Game Title', 'Halo_ Reach (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Disc', 'Gears of War 3 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Screenshot - Gameplay', 'Red Dead Redemption (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Clear Logo', 'Dante_s Inferno (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Box - Front', 'Project Gotham Racing 4 (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Microsoft Xbox 360', 'Box - Front', 'Fable II_ Platinum Hits (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Box - Front', 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Video - Snap', 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Screenshot - Game Title', 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Clear Logo', 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Video - Snap', 'Phantasy Star (USA, Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Clear Logo', 'Phantasy Star (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Screenshot - Game Title', 'Wonder Boy III - The Dragon_s Trap (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Box - Front', 'Wonder Boy III - The Dragon_s Trap (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Box - Front', 'Addams Family, The (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Master System', 'Clear Logo', '20 em 1 (Brazil)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Box - Front', 'Sonic The Hedgehog (World) (v1.1)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Video - Snap', 'Sonic The Hedgehog (World) (v1.1)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Clear Logo', 'Sonic The Hedgehog (World) (v1.1)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Box - Front', 'Sonic The Hedgehog - Triple Trouble (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Video - Snap', 'Shinobi (USA, Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Box - Front', 'Addams Family, The (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Sega Game Gear', 'Clear Logo', 'Sonic Chaos (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Box - Front', 'Donkey Kong (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Video - Snap', 'Donkey Kong (USA, Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Screenshot - Game Title', 'Donkey Kong (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Clear Logo', 'Donkey Kong (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Video - Snap', 'Zaxxon (USA, Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Clear Logo', 'Zaxxon (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Screenshot - Game Title', 'Qbert (USA)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Cart - Front', 'Venture (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Arcade - Marquee', 'Venture (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'ColecoVision', 'Box - Front', 'Dam Busters, The (USA, Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Mattel Intellivision', 'Box - Front', 'Astrosmash (World)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Mattel Intellivision', 'Video - Snap', 'Astrosmash (World)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Mattel Intellivision', 'Clear Logo', 'Astrosmash (World)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Mattel Intellivision', 'Video - Snap', 'Advanced D&D - Treasure of Tarmin (World)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Mattel Intellivision', 'Clear Logo', 'B-17 Bomber (World)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Mattel Intellivision', 'Box - Front', 'Q-bert (World)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Box - Front', 'GunPey (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Video - Snap', 'GunPey (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Screenshot - Game Title', 'GunPey (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Clear Logo', 'GunPey (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Video - Snap', 'Kaze no Klonoa - Moonlight Museum (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Screenshot - Game Title', 'Rockman & Forte - Mirai Kara no Chousensha (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Cart - Front', 'Makaimura for WonderSwan (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Arcade - Marquee', 'Makaimura for WonderSwan (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan', 'Clear Logo', 'Chocobo no Fushigi na Dungeon for WonderSwan (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Box - Front', 'Final Fantasy (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Video - Snap', 'Final Fantasy (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Screenshot - Game Title', 'Final Fantasy (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Clear Logo', 'Final Fantasy (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Video - Snap', 'Dicing Knight. (Japan)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Screenshot - Game Title', 'Golden Axe (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Clear Logo', 'Digital Monster Card Game - Ver. WonderSwan Color (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Cart - Front', 'Blue Wing Blitz (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'WonderSwan Color', 'Arcade - Marquee', 'Blue Wing Blitz (Japan)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga', 'Box - Front', 'ShadowOfTheBeast_v2.1b_1357-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga', 'Box - Front', 'Lemmings_v1.4_1Disk_0270-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga', 'Video - Snap', 'Lemmings-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga', 'Clear Logo', 'Lemmings-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga', 'Box - Front', 'CannonFodder_v1.0_0860-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga CD32', 'Box - Front', 'Lemmings-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga CD32', 'Box - Front', 'Alien Breed 3D (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga CD32', 'Box - Front', 'Cannon Fodder (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga CD32', 'Video - Snap', 'Cannon Fodder (Europe)-01.mp4'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga CD32', 'Screenshot - Game Title', 'Cannon Fodder (Europe)-01.png'));
  writeFile(path.join('Dewey Images Artwork for Arcade Assistant General Questions', 'Commodore Amiga CD32', 'Clear Logo', 'Cannon Fodder (Europe)-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Bonk_s Adventure-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Bonk_s Adventure-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Bonk_s Adventure.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Blazing Lazers-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Blazing Lazers-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Blazing Lazers.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'R-Type-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'R-Type-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'R-Type.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Splatterhouse-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Splatterhouse-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Splatterhouse.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Galaga _90-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Galaga _90-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'NEC TurboGrafx-16', 'Galaga _90.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'NEC TurboGrafx-16', 'Box - Front', 'Devil_s Crush_ Naxat Pinball-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'NEC TurboGrafx-16', 'Devil_s Crush_ Naxat Pinball-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation', 'Box - Front', 'Xenogears-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sony Playstation', 'Xenogears-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sony Playstation', 'Xenogears.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Box - Front', 'God of War-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Disc', 'God of War-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sony Playstation 2', 'God of War-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Sony Playstation 2', 'God of War.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Box - Front', 'Gran Turismo 3-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation 2', 'Disc', 'Gran Turismo 3-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation 3', 'Box - Front', 'God of War III-01.png'));
  writeFile(path.join('LaunchBox', 'Images', 'Sony Playstation 3', 'Disc', 'God of War III-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Sony Playstation 3', 'God of War III-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Metroid Fusion-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Metroid Fusion-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'Metroid Fusion.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Metroid_ Zero Mission-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Metroid_ Zero Mission-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'Metroid_ Zero Mission.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Sonic Advance-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Sonic Advance-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Mario Kart_ Super Circuit-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Mario Kart_ Super Circuit-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'Mario Kart_ Super Circuit.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'The Legend of Zelda_ The Minish Cap-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'The Legend of Zelda_ The Minish Cap-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy Advance', 'The Legend of Zelda_ The Minish Cap.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy Advance', 'Box - Front', 'Advance Wars-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy Advance', 'Advance Wars-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Tetris-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Tetris-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Tetris.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Super Mario Land-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Super Mario Land-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Super Mario Land.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Super Mario Land 2_ 6 Golden Coins-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Super Mario Land 2_ 6 Golden Coins-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Super Mario Land 2_ 6 Golden Coins.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'The Legend of Zelda_ Link_s Awakening-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'The Legend of Zelda_ Link_s Awakening-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'The Legend of Zelda_ Link_s Awakening.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Metroid II_ Return of Samus-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Metroid II_ Return of Samus-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Kirby_s Dream Land-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Kirby_s Dream Land-01.mp4'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Donkey Kong-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Donkey Kong-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Donkey Kong.pdf'));
  writeFile(path.join('LaunchBox', 'Images', 'Nintendo Game Boy', 'Box - Front', 'Pac-Man-01.png'));
  writeFile(path.join('LaunchBox', 'Videos', 'Nintendo Game Boy', 'Pac-Man-01.mp4'));
  writeFile(path.join('LaunchBox', 'Manuals', 'Nintendo Game Boy', 'Pac-Man.pdf'));
  writeFile(path.join('LaunchBox', 'Videos', 'Daphne', 'Dragon_s Lair-01.mp4'));
  writeFile(path.join('LaunchBox', 'Videos', 'Daphne', 'Dragon_s Lair II_ Time Warp-01.mp4'));

  jest.resetModules();
  const launchboxIndex = await import('../services/launchboxIndex.js');
  const deweyResolve = await import('../routes/deweyResolve.js');
  deweyResolveRoutes = deweyResolve.default;
  await launchboxIndex.initIndex({ preferBackendSnapshot: false });

  app = express();
  app.use(express.json());
  app.use('/api/dewey/resolve', deweyResolveRoutes);
});

beforeEach(() => {
  global.fetch = jest.fn();
});

afterEach(() => {
  jest.restoreAllMocks();
});

afterAll(() => {
  global.fetch = originalFetch;
  if (originalDriveRoot === undefined) delete process.env.AA_DRIVE_ROOT;
  else process.env.AA_DRIVE_ROOT = originalDriveRoot;
  if (originalIndexPath === undefined) delete process.env.DEWEY_IMAGE_INDEX_PATH;
  else process.env.DEWEY_IMAGE_INDEX_PATH = originalIndexPath;
  if (originalKnowledgeIndexPath === undefined) delete process.env.DEWEY_KNOWLEDGE_INDEX_PATH;
  else process.env.DEWEY_KNOWLEDGE_INDEX_PATH = originalKnowledgeIndexPath;
  if (originalWebFallback === undefined) delete process.env.DEWEY_WEB_IMAGE_FALLBACK;
  else process.env.DEWEY_WEB_IMAGE_FALLBACK = originalWebFallback;
  if (originalLlmFirst === undefined) delete process.env.DEWEY_LLM_FIRST;
  else process.env.DEWEY_LLM_FIRST = originalLlmFirst;
  if (tempRoot) fs.rmSync(tempRoot, { recursive: true, force: true });
});

describe('Dewey resolve route web fallback priority', () => {
  it('returns structured diagnostics when unexpected resolve failures reach the outer catch', async () => {
    const failure = new Error('fixture resolve failure');
    failure.status = 418;
    failure.code = 'fixture_resolve_failure';
    failure.details = { fixture: 'throwing_body' };

    const failingApp = express();
    failingApp.use((req, _res, next) => {
      // WHY(DEWEY-RESOLVE-ERROR): the route has few injectable seams; a throwing body getter exercises only the outer catch.
      Object.defineProperty(req, 'body', {
        configurable: true,
        get() {
          throw failure;
        },
      });
      next();
    });
    failingApp.use('/api/dewey/resolve', deweyResolveRoutes);

    const response = await request(failingApp)
      .post('/api/dewey/resolve')
      .send({ message: 'show me a cabinet' })
      .expect(418);

    expect(response.body).toMatchObject({
      error: 'fixture_resolve_failure',
      message: 'fixture resolve failure',
      diagnostic: {
        reason: 'resolve_error',
        persona: 'dewey',
        code: 'fixture_resolve_failure',
        details: { fixture: 'throwing_body' },
      },
    });
  });

  it('uses LLM-first exact NES console photo without arcade marquee substitution', async () => {
    process.env.DEWEY_LLM_FIRST = '1';

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me an NES',
        llm_title: 'Nintendo Entertainment System Console',
        llm_platform: 'NES',
        llm_media_type: 'Console Photo',
      })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      catalogStatus: 'hit',
      requestedMediaFound: true,
      requestedMediaType: 'Console Photo',
      localAlternateUsed: false,
      crossPlatformAlternateUsed: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Nintendo Entertainment System Console',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Console Photo',
      platform: 'Nintendo Entertainment System',
      sourceTree: 'dewey_artwork',
    });
    expect(response.body.primaryMedia.url).toContain('Console%20Photo');
    expect(response.body.primaryMedia.url).not.toContain('Arcade%20-%20Marquee');
  });

  it('uses LLM-first exact Dreamcast console photo as hardware media', async () => {
    process.env.DEWEY_LLM_FIRST = '1';

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Dreamcast',
        llm_title: 'Dreamcast',
        llm_platform: 'Dreamcast',
        llm_media_type: 'Console Photo',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      catalogStatus: 'hit',
      requestedMediaFound: true,
      requestedMediaType: 'Console Photo',
      localAlternateUsed: false,
      crossPlatformAlternateUsed: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Sega Dreamcast Console',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Console Photo',
      platform: 'Sega Dreamcast',
      sourceTree: 'dewey_artwork',
    });
  });

  it('uses LLM-first exact NES controller without falling back to arcade controls', async () => {
    process.env.DEWEY_LLM_FIRST = '1';

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'show me the NES controller',
        llm_title: 'NES',
        llm_platform: 'NES',
        llm_media_type: 'Controller',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      catalogStatus: 'hit',
      requestedMediaFound: true,
      requestedMediaType: 'Controller',
      localAlternateUsed: false,
      crossPlatformAlternateUsed: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Nintendo Entertainment System Controller',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Controller',
      platform: 'Nintendo Entertainment System',
    });
    expect(JSON.stringify(response.body)).not.toContain('Arcade - Controls Information');
  });

  it('uses unambiguous exact NES accessory alias for bare Zapper requests', async () => {
    process.env.DEWEY_LLM_FIRST = '1';

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'show me the Zapper',
        llm_title: 'Zapper',
        llm_media_type: 'Accessories',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      catalogStatus: 'hit',
      requestedMediaFound: true,
      requestedMediaType: 'Accessories',
      localAlternateUsed: false,
      crossPlatformAlternateUsed: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Nintendo Entertainment System Zapper',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Accessories',
      platform: 'Nintendo Entertainment System',
    });
  });

  it('returns an honest LLM-first media miss without local alternate copy', async () => {
    process.env.DEWEY_LLM_FIRST = '1';

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'show me the box it came in',
        llm_title: 'Nintendo Entertainment System Console',
        llm_platform: 'NES',
        llm_media_type: 'Box - Front',
      })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'media_miss',
      requestedMediaFound: false,
      requestedMediaType: 'Box - Front',
      localAlternateUsed: false,
      crossPlatformAlternateUsed: false,
      images: [],
    });
    expect(response.body.localAlternateNote || '').toBe('');
    expect(JSON.stringify(response.body)).not.toContain('No local Box Art was found');
    expect(JSON.stringify(response.body)).not.toContain('Arcade - Marquee');
  });

  it('returns an honest LLM-first miss when a handheld has no controller cell', async () => {
    process.env.DEWEY_LLM_FIRST = '1';

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'show me the Game Boy controller',
        llm_title: 'Game Boy',
        llm_platform: 'Game Boy',
        llm_media_type: 'Controller',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      requestedTitle: 'Nintendo Game Boy Controller',
      requestedMediaType: 'Controller',
      requestedMediaFound: false,
      localAlternateUsed: false,
      crossPlatformAlternateUsed: false,
      images: [],
      primaryMedia: null,
    });
    expect(['miss', 'media_miss']).toContain(response.body.catalogStatus);
    expect(JSON.stringify(response.body)).not.toContain('Console Photo');
    expect(JSON.stringify(response.body)).not.toContain('Nintendo Game Boy Console-01');
  });

  it('returns requested-vs-resolved title truth for Street Fighter 2 cabinet media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the Street Fighter 2 cabinet' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedTitle: 'street fighter 2',
      resolvedTitle: 'Street Fighter II: The World Warrior',
      titleMatchStatus: 'alias',
      closestMatchUsed: false,
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'Street Fighter II: The World Warrior',
      platform: 'Arcade MAME',
    });
    expect(response.body.images[0]).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
  });

  it('defaults bare Super Mario Bros media asks to a found local visual overview', async () => {
    global.fetch.mockResolvedValueOnce(webResponse());

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Super Mario Bros' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      source: 'launchbox-xml',
      requestedTitle: 'super mario bros',
      resolvedTitle: 'Super Mario Bros.',
      requestedMediaFound: true,
      requestedMediaType: 'visual overview',
      localAlternateUsed: false,
      webFallbackAttempted: false,
      webFallbackStatus: 'not_attempted',
    });
    expect(response.body.needsClarification).toBeUndefined();
    expect(response.body.game).toMatchObject({
      title: 'Super Mario Bros.',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.localAlternateNote || '').toBe('');
  });

  it('asks for one title when a media request names Pac-Man and E.T.', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Show me pictures of Pac-Man and E.T.' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: false,
      source: 'needs_clarification',
      needsClarification: true,
      clarificationType: 'multi_subject_media_request',
      requestedMediaFound: false,
      localAlternateUsed: false,
      primaryMedia: null,
    });
    expect(response.body.ambiguityCandidates.map(candidate => candidate.title)).toEqual([
      'Pac Man',
      'E.T. the Extra-Terrestrial',
    ]);
  });

  it('goes straight to arcade cabinet media for definitive Super Mario Bros arcade wording', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the Super Mario Bros arcade cabinet' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Vs. Super Mario Bros.',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.needsClarification).toBeUndefined();
    expect(response.body.game).toMatchObject({
      title: 'Vs. Super Mario Bros.',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(response.body.contextMedia).toEqual([]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'missing',
    });
  });

  it('resolves Run & Gun R.K. cabinet wording to the local arcade cabinet', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Show me Run & Gun, R.K. Cabinet.' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      requestedTitle: 'run and gun',
      resolvedTitle: 'Run and Gun',
      matchStrategy: 'title_regex_preferred_platform',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
      localAlternateUsed: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
  });

  it('resolves common Ms. Packman spelling to Ms. Pac-Man arcade media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Show me a Ms. Packman arcade cabinet.' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      requestedTitle: 'ms packman',
      resolvedTitle: 'Ms. Pac-Man',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
      localAlternateUsed: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Ms. Pac-Man',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade',
      sourceTree: 'dewey_artwork',
    });
    expect(response.body.primaryMedia.url).toContain('Ms.%20Pac-Man-01.png');
  });

  it('uses Dewey artwork cabinet media before LaunchBox box-art fallback for Pac-Man', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Show me a Pac-Man arcade cabinet.' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Pac Man',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
      localAlternateUsed: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade',
      sourceTree: 'dewey_artwork',
    });
    expect(response.body.primaryMedia.url).toContain('Pac-Man-01.png');
  });

  it('does not ask for platform clarification when an ambiguous arcade title has requested video media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me a video snap of Robotron' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Robotron: 2084',
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
      webFallbackAttempted: false,
    });
    expect(response.body.needsClarification).toBeUndefined();
    expect(response.body.game).toMatchObject({
      title: 'Robotron: 2084',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia.url).toContain('Robotron_%202084-01.mp4');
  });

  it('goes straight to console box art for definitive NES Super Mario Bros wording', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me NES Super Mario Bros box art' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Super Mario Bros.',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'Super Mario Bros.',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
    });
    expect(response.body.manuals[0]).toMatchObject({
      kind: 'manual',
      folder: 'Manual',
      sourceTree: 'launchbox_manuals',
    });
    expect(response.body.primaryManual.url).toContain('/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros..pdf');
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(response.body.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it('locks explicit NES Pac-Man wording to the NES bundle', async () => {
    for (const message of ['Pacman NES', 'Pac-Man NES', 'Show me a Pac-Man for the NES.']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body).toMatchObject({
        found: true,
        resolvedTitle: 'Pac-Man',
        requestedMediaFound: true,
      });
      expect(response.body.game).toMatchObject({
        title: 'Pac-Man',
        platform: 'Nintendo Entertainment System',
      });
      expect(response.body.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Nintendo Entertainment System',
      });
      expect(response.body.videos[0]).toMatchObject({
        kind: 'video',
        platform: 'Nintendo Entertainment System',
      });
      expect(response.body.primaryManual).toMatchObject({
        kind: 'manual',
        folder: 'Manual',
      });
      expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
      expect(response.body.diagnostics).toMatchObject({
        manualStatus: 'found',
      });
    }
  });

  it('uses active NES platform context for bare Pac-Man follow-ups without reusing the old title', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Pacman',
        active_platform: 'Nintendo Entertainment System',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Pac-Man',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: 'Pac-Man',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
  });

  it('lets explicit arcade wording override active NES platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Pac-Man arcade cabinet',
        active_platform: 'Nintendo Entertainment System',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Pac Man',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'Pac Man',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade',
    });
    expect(response.body.contextMedia).toEqual([]);
  });

  it('does not fall back to arcade when a requested NES title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter NES' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Nintendo Entertainment System',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it('locks explicit SNES title wording to the SNES bundle', async () => {
    for (const message of [
      'Super Mario World SNES',
      'Tell me about Super Mario World on Super Nintendo',
      'Show me Super Metroid SNES',
    ]) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body).toMatchObject({
        found: true,
        requestedMediaFound: true,
      });
      expect(response.body.game).toMatchObject({
        platform: 'Super Nintendo Entertainment System',
      });
      expect(response.body.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Super Nintendo Entertainment System',
      });
      expect(response.body.videos[0]).toMatchObject({
        kind: 'video',
        platform: 'Super Nintendo Entertainment System',
      });
      expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
      expect(response.body.diagnostics).toMatchObject({
        manualStatus: 'found',
      });
    }
  });

  it('uses active SNES platform context for bare NBA Jam follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'NBA Jam',
        active_platform: 'Super Nintendo Entertainment System',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'NBA Jam',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: 'NBA Jam',
      platform: 'Super Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Super Nintendo Entertainment System',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
  });

  it('lets explicit arcade wording override active SNES platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the NBA Jam arcade cabinet',
        active_platform: 'Super Nintendo Entertainment System',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'NBA Jam',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'NBA Jam',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(response.body.contextMedia).toEqual([]);
  });

  it('does not fall back to arcade when a requested SNES title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter SNES' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Super Nintendo Entertainment System',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it.each([
    ['Sega Genesis Sonic the Hedgehog', 'Sonic the Hedgehog', 'missing'],
    ['Sonic the Hedgehog Genesis', 'Sonic the Hedgehog', 'missing'],
    ['Sonic the Hedgehog Mega Drive', 'Sonic the Hedgehog', 'missing'],
    ['Mortal Kombat Genesis', 'Mortal Kombat', 'missing'],
    ['NBA Jam Genesis', 'NBA Jam', 'missing'],
    ['Phantasy Star IV Genesis', 'Phantasy Star IV', 'found'],
    ['Shinobi III Genesis', 'Shinobi III: Return of the Ninja Master', 'missing'],
    ['Streets of Rage 2 Genesis', 'Streets of Rage 2', 'found'],
  ])('locks explicit Genesis wording "%s" to the Genesis bundle', async (message, expectedTitle, expectedManualStatus) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Genesis',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Genesis',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Sega Genesis',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: expectedManualStatus,
    });
  });

  it.each([
    ['Golden Axe Genesis', 'Golden Axe'],
    ['Altered Beast Mega Drive', 'Altered Beast'],
  ])('returns verified Genesis artwork-only media for %s', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      source: 'dewey_artwork',
      matchStrategy: 'dewey_artwork_media_only',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Genesis',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      sourceTree: 'dewey_artwork',
      platform: 'Sega Genesis',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'missing',
    });
  });

  it('uses active Genesis platform context for bare NBA Jam follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'NBA Jam',
        active_platform: 'Sega Genesis',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'NBA Jam',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: 'NBA Jam',
      platform: 'Sega Genesis',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Genesis',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('lets explicit arcade wording override active Genesis platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the NBA Jam arcade cabinet',
        active_platform: 'Sega Genesis',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'NBA Jam',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'NBA Jam',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(response.body.contextMedia).toEqual([]);
  });

  it('does not fall back to arcade when a requested Genesis title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Sega Genesis Street Fighter' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Sega Genesis',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it.each([
    ['Sega Dreamcast Crazy Taxi', 'Crazy Taxi'],
    ['Crazy Taxi Dreamcast', 'Crazy Taxi'],
    ['Tell me about Soulcalibur on Dreamcast', 'Soulcalibur'],
    ['Sonic Adventure DC', 'Sonic Adventure'],
  ])('locks explicit Dreamcast wording "%s" to the Dreamcast bundle', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Dreamcast',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it('uses active Dreamcast platform context for bare Crazy Taxi follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Crazy Taxi',
        active_platform: 'Sega Dreamcast',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Crazy Taxi',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: 'Crazy Taxi',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('lets explicit arcade wording override active Dreamcast platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Crazy Taxi arcade cabinet',
        active_platform: 'Sega Dreamcast',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Crazy Taxi',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'Crazy Taxi',
      platform: 'Sega Naomi',
    });
    expect(response.body.contextMedia).toEqual([]);
  });

  it('does not fall back to arcade when a requested Dreamcast title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter Dreamcast' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Sega Dreamcast',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it('keeps Dreamcast missing-video cards box-first without a fake video link', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Jet Set Radio Dreamcast' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Jet Set Radio',
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Jet Set Radio',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Dreamcast',
    });
    expect(response.body.videos).toEqual([]);
    expect(response.body.primaryVideo).toBeNull();
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'manual']));
    expect(response.body.contextMedia.map(item => item.kind)).not.toContain('video');
  });

  it('resolves KB-only PlayStation titles from Dewey knowledge and artwork without marking them playable', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Tell me about Metal Gear Solid on PlayStation' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Metal Gear Solid',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Metal Gear Solid',
      platform: 'Sony Playstation',
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation',
      sourceTree: 'dewey_artwork',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'found',
      playableStatus: 'not_installed',
      manualStatus: 'missing',
    });
  });

  it('keeps installed PlayStation titles playable while adding KB diagnostics and bundle media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Xenogears PS1' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Xenogears',
      mediaOnlyArchiveMatch: false,
      playableMetadata: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Xenogears',
      platform: 'Sony Playstation',
      knowledgeMetadata: true,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'found',
      playableStatus: 'installed',
      manualStatus: 'found',
    });
  });

  it('keeps explicit PlayStation disc media primary while carrying box context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the Final Fantasy VII PlayStation disc' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Final Fantasy VII',
      requestedMediaFound: true,
      requestedMediaType: 'Disc',
      mediaOnlyArchiveMatch: true,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation',
    });
    expect(response.body.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation',
    });
  });

  it('resolves KB-only PlayStation 2 titles from Dewey knowledge and artwork without marking them playable', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Tell me about Final Fantasy X on PS2' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Final Fantasy X',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Final Fantasy X',
      platform: 'Sony Playstation 2',
      knowledgeMetadata: true,
      playableMetadata: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'found',
      playableStatus: 'not_installed',
      videoStatus: 'missing',
      manualStatus: 'missing',
    });
  });

  it('keeps installed PlayStation 2 titles playable while adding KB diagnostics and bundle media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'God of War PS2' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'God of War',
      mediaOnlyArchiveMatch: false,
      playableMetadata: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'God of War',
      platform: 'Sony Playstation 2',
      knowledgeMetadata: true,
      playableMetadata: true,
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      folder: 'Disc',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.primaryVideo).toMatchObject({
      kind: 'video',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.primaryManual).toMatchObject({
      kind: 'manual',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'found',
      playableStatus: 'installed',
      videoStatus: 'found',
      manualStatus: 'found',
    });
  });

  it('keeps explicit PlayStation 2 disc media primary while carrying box context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the Final Fantasy X PlayStation 2 disc' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Final Fantasy X',
      requestedMediaType: 'Disc',
      requestedMediaFound: true,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation 2',
    });
  });

  it('uses active PlayStation 2 platform context for bare follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'God of War', active_platform: 'Sony Playstation 2' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'God of War',
    });
    expect(response.body.game).toMatchObject({
      platform: 'Sony Playstation 2',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 2',
    });
  });

  it('resolves KB-only PlayStation 3 titles from Dewey knowledge and artwork without marking them playable', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Batman Arkham Asylum PS3' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Batman: Arkham Asylum',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Batman: Arkham Asylum',
      platform: 'Sony Playstation 3',
      knowledgeMetadata: true,
      playableMetadata: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
      sourceTree: 'dewey_artwork',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      kind: 'video',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'found',
      playableStatus: 'not_installed',
      videoStatus: 'found',
      manualStatus: 'missing',
    });
  });

  it('keeps installed PlayStation 3 titles playable while adding KB diagnostics and bundle media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Tell me about God of War III on PlayStation 3' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'God of War III',
      mediaOnlyArchiveMatch: false,
      playableMetadata: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'God of War III',
      platform: 'Sony Playstation 3',
      knowledgeMetadata: true,
      playableMetadata: true,
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.contextMedia[0]).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      kind: 'video',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.contextMedia[2]).toMatchObject({
      folder: 'Disc',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'found',
      playableStatus: 'installed',
      videoStatus: 'found',
      manualStatus: 'missing',
    });
  });

  it('keeps explicit PlayStation 3 disc media primary while carrying box and video context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the God of War III PS3 disc' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'God of War III',
      requestedMediaType: 'Disc',
      requestedMediaFound: true,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      kind: 'video',
      platform: 'Sony Playstation 3',
    });
    expect(response.body.contextMedia[2]).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sony Playstation 3',
    });
  });

  it.each([
    ['Grand Theft Auto V PS3', 'Grand Theft Auto V'],
    ['NBA Jam', 'NBA Jam'],
    ['Ridge Racer 7', 'Ridge Racer 7'],
  ])('uses PlayStation 3 platform context for %s', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message, active_platform: 'Sony Playstation 3' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Sony Playstation 3',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sony Playstation 3',
    });
  });

  it('lets explicit arcade wording override active PlayStation 3 platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the NBA Jam arcade cabinet',
        active_platform: 'Sony Playstation 3',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game.platform).toMatch(/Arcade/);
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('does not fall back to arcade when a requested PlayStation 3 title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter PS3' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Sony Playstation 3',
    });
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it.each([
    'PS2 Batman Arkham Asylum',
    'PSP Batman Arkham Asylum',
    'PS4 Batman Arkham Asylum',
    'PS5 Batman Arkham Asylum',
    'PlayStation Batman Arkham Asylum',
    'Sony Batman Arkham Asylum',
  ])('does not treat "%s" as a PlayStation 3 hard lock', async (message) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(response.body.game?.platform).not.toBe('Sony Playstation 3');
    expect(response.body.preferredPlatform).not.toBe('Sony Playstation 3');
    expect(response.body.primaryMedia?.platform).not.toBe('Sony Playstation 3');
  });

  it.each([
    ['Metroid Fusion GBA', 'Metroid Fusion', 'found'],
    ['Tell me about Metroid Fusion on Game Boy Advance', 'Metroid Fusion', 'found'],
    ['Show me Sonic Advance GBA', 'Sonic Advance', 'missing'],
    ['Metroid Zero Mission GameBoy Advance', 'Metroid: Zero Mission', 'found'],
    ['Advance Wars GBA', 'Advance Wars', 'missing'],
  ])('locks explicit GBA wording "%s" to the GBA bundle', async (message, expectedTitle, expectedManualStatus) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy Advance',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy Advance',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Nintendo Game Boy Advance',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: expectedManualStatus,
    });
  });

  it('uses active GBA platform context for bare Mario Kart follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Mario Kart',
        active_platform: 'Nintendo Game Boy Advance',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Mario Kart: Super Circuit',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: 'Mario Kart: Super Circuit',
      platform: 'Nintendo Game Boy Advance',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy Advance',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
  });

  it('lets explicit arcade wording override active GBA platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Street Fighter arcade cabinet',
        active_platform: 'Nintendo Game Boy Advance',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Street Fighter',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'Street Fighter',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(response.body.contextMedia).toEqual([]);
  });

  it('does not fall back to another platform when a requested GBA title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter GBA' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Nintendo Game Boy Advance',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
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
  ])('locks explicit Game Boy wording "%s" to the Game Boy bundle', async (message, expectedTitle, expectedManualStatus) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Nintendo Game Boy',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: expectedManualStatus,
    });
  });

  it.each([
    ['Pac-Man', 'Pac-Man'],
    ['Donkey Kong', 'Donkey Kong'],
  ])('uses active Game Boy platform context for bare %s follow-ups', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message,
        active_platform: 'Nintendo Game Boy',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('lets explicit arcade wording override active Game Boy platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Pac-Man arcade cabinet',
        active_platform: 'Nintendo Game Boy',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game.platform).toMatch(/Arcade/);
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('does not fall back to arcade when a requested Game Boy title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: '1942 Game Boy' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Nintendo Game Boy',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it.each([
    ['Pac-Man Atari 2600', 'Pac-Man'],
    ['Space Invaders 2600', 'Space Invaders'],
    ['Tell me about Adventure on Atari 2600', 'Adventure'],
    ['Asteroids Atari VCS', 'Asteroids'],
  ])('locks explicit Atari 2600 wording "%s" to the Atari 2600 bundle', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 2600',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari 2600',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Atari 2600',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it.each([
    ['Pac-Man', 'Pac-Man'],
    ['Asteroids', 'Asteroids'],
    ['Donkey Kong', 'Donkey Kong'],
  ])('uses active Atari 2600 platform context for bare %s follow-ups', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message,
        active_platform: 'Atari 2600',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 2600',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Atari 2600',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('lets explicit arcade wording override active Atari 2600 platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Pac-Man arcade cabinet',
        active_platform: 'Atari 2600',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game.platform).toMatch(/Arcade/);
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it.each(['Atari Pac-Man', 'VCS Pac-Man'])('does not treat bare family wording "%s" as an Atari 2600 lock', async (message) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(response.body.game?.platform).not.toBe('Atari 2600');
    expect(response.body.primaryMedia?.platform).not.toBe('Atari 2600');
    expect(response.body.preferredPlatform).not.toBe('Atari 2600');
  });

  it('does not fall back to arcade when a requested Atari 2600 title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter Atari 2600' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Atari 2600',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it.each([
    ['Galaga Atari 7800', 'Galaga'],
    ['Galaga 7800', 'Galaga'],
    ['Tell me about Food Fight on Atari 7800', 'Food Fight'],
  ])('locks explicit Atari 7800 wording "%s" to the Atari 7800 bundle', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 7800',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari 7800',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Atari 7800',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it.each([
    ['Galaga', 'Galaga'],
    ['Robotron: 2084', 'Robotron: 2084'],
    ['Donkey Kong', 'Donkey Kong'],
  ])('uses active Atari 7800 platform context for bare %s follow-ups', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message,
        active_platform: 'Atari 7800',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 7800',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Atari 7800',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('lets explicit arcade wording override active Atari 7800 platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Atari 7800',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game.platform).toMatch(/Arcade/);
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('does not treat bare Atari as an Atari 7800 lock', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Atari Galaga' })
      .expect(200);

    expect(response.body.game?.platform).not.toBe('Atari 7800');
    expect(response.body.primaryMedia?.platform).not.toBe('Atari 7800');
    expect(response.body.preferredPlatform).not.toBe('Atari 7800');
  });

  it('does not fall back to arcade when a requested Atari 7800 title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter Atari 7800' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Atari 7800',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it('keeps missing Atari 7800 manuals diagnostic-only', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Super Huey UH-1X Atari 7800' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Super Huey UH-1X',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Atari 7800',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'missing',
    });
  });

  it.each([
    ['California Games Atari Lynx', 'California Games'],
    ['California Games Lynx', 'California Games'],
    ['Tell me about Blue Lightning on Atari Lynx', 'Blue Lightning'],
  ])('locks explicit Atari Lynx wording "%s" to the Atari Lynx bundle', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari Lynx',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari Lynx',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Atari Lynx',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it.each([
    ['Rampage', 'Rampage'],
    ['Klax', 'Klax'],
    ['Double Dragon', 'Double Dragon'],
  ])('uses active Atari Lynx platform context for bare %s follow-ups', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message,
        active_platform: 'Atari Lynx',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Atari Lynx',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Atari Lynx',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('lets explicit arcade wording override active Atari Lynx platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Rampage arcade cabinet',
        active_platform: 'Atari Lynx',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game.platform).toMatch(/Arcade/);
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('does not treat bare Atari as an Atari Lynx lock', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Atari Rampage' })
      .expect(200);

    expect(response.body.game?.platform).not.toBe('Atari Lynx');
    expect(response.body.primaryMedia?.platform).not.toBe('Atari Lynx');
    expect(response.body.preferredPlatform).not.toBe('Atari Lynx');
  });

  it('does not fall back to arcade when a requested Atari Lynx title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter Atari Lynx' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Atari Lynx',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it.each(['Raiden Atari Lynx', 'Double Dragon Atari Lynx', 'NFL Football Atari Lynx'])(
    'keeps missing Atari Lynx manuals diagnostic-only for "%s"',
    async (message) => {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body).toMatchObject({
        found: true,
      });
      expect(response.body.game).toMatchObject({
        platform: 'Atari Lynx',
      });
      expect(response.body.primaryMedia).toMatchObject({
        folder: 'Box - Front',
        platform: 'Atari Lynx',
      });
      expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
      expect(response.body.manuals).toEqual([]);
      expect(response.body.primaryManual).toBeNull();
      expect(response.body.diagnostics).toMatchObject({
        manualStatus: 'missing',
      });
    }
  );

  it.each([
    ['Mario Kart: Double Dash!! GameCube', 'Mario Kart: Double Dash!!', 'found'],
    ['Tell me about Mario Kart Double Dash on Nintendo GameCube', 'Mario Kart: Double Dash!!', 'found'],
    ['Tell me about Metroid Prime on GCN', 'Metroid Prime', 'missing'],
  ])('locks explicit GameCube wording "%s" to the GameCube bundle', async (message, expectedTitle, expectedManualStatus) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo GameCube',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo GameCube',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'Nintendo GameCube',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: expectedManualStatus,
    });
    if (expectedManualStatus === 'found') {
      expect(response.body.contextMedia.map(item => item.kind)).toContain('manual');
    } else {
      expect(response.body.manuals).toEqual([]);
      expect(response.body.primaryManual).toBeNull();
    }
  });

  it('uses active GameCube platform context for bare Mario Kart follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Mario Kart',
        active_platform: 'Nintendo GameCube',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Mario Kart: Double Dash!!',
    });
    expect(response.body.game).toMatchObject({
      title: 'Mario Kart: Double Dash!!',
      platform: 'Nintendo GameCube',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo GameCube',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
  });

  it('lets explicit arcade wording override active GameCube platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Street Fighter arcade cabinet',
        active_platform: 'Nintendo GameCube',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Street Fighter',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game).toMatchObject({
      title: 'Street Fighter',
      platform: 'Arcade MAME',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
    expect(response.body.contextMedia).toEqual([]);
  });

  it('does not fall back to arcade when a requested GameCube title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter GameCube' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'Nintendo GameCube',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it('does not treat bare GC as a GameCube hard lock', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'GC Street Fighter' })
      .expect(200);

    expect(response.body.game?.platform).not.toBe('Nintendo GameCube');
    expect(response.body.primaryMedia?.platform).not.toBe('Nintendo GameCube');
    expect(response.body.preferredPlatform).not.toBe('Nintendo GameCube');
  });

  it('resolves The Last Ninja on C64 to Commodore 64 archive media instead of Atari ST', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me The Last Ninja on C64' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Last Ninja',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'The Last Ninja',
      platform: 'Commodore 64',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Commodore 64',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
  });

  it('honors explicit C64 video and title-screen media requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Impossible Mission C64 video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Impossible Mission',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.game).toMatchObject({
      platform: 'Commodore 64',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Commodore 64',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Impossible Mission C64 title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Impossible Mission',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(titleResponse.body.game).toMatchObject({
      platform: 'Commodore 64',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Commodore 64',
    });
  });

  it('uses active C64 platform context for bare follow-ups and lets arcade wording override it', async () => {
    const c64Response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Boulder Dash',
        active_platform: 'Commodore 64',
      })
      .expect(200);

    expect(c64Response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Boulder Dash',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(c64Response.body.game).toMatchObject({
      title: 'Boulder Dash',
      platform: 'Commodore 64',
    });
    expect(c64Response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Commodore 64',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Commodore 64',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
    expect(arcadeResponse.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('deduplicates C64 platform-ambiguity choices by title and platform', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me The Last Ninja' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      needsClarification: true,
      clarificationType: 'platform_context',
    });
    expect(response.body.ambiguityCandidates.map(candidate => `${candidate.title} / ${candidate.platform}`)).toEqual([
      'The Last Ninja / Commodore 64',
      'The Last Ninja / Atari ST',
    ]);
  });

  it('resolves WHDLoad-style Amiga archive filenames from natural title wording', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Shadow of the Beast Amiga' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expect.stringMatching(/^Shadow Of The Beast$/i),
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expect.stringMatching(/^Shadow Of The Beast$/i),
      platform: 'Commodore Amiga',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Commodore Amiga',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors Amiga video and logo requests without inventing missing title-screen media', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Lemmings Amiga video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Lemmings',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Commodore Amiga',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Lemmings Amiga logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Lemmings',
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Commodore Amiga',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Lemmings Amiga title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Lemmings',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(titleResponse.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
    expect(titleResponse.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
  });

  it('uses active Amiga platform context for bare follow-ups and lets arcade wording override it', async () => {
    const amigaResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Lemmings',
        active_platform: 'Commodore Amiga',
      })
      .expect(200);

    expect(amigaResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Lemmings',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(amigaResponse.body.game).toMatchObject({
      title: 'Lemmings',
      platform: 'Commodore Amiga',
    });
    expect(amigaResponse.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Commodore Amiga',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Commodore Amiga',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
    expect(arcadeResponse.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('resolves explicit CD32 wording to Commodore Amiga CD32 archive media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alien Breed 3D CD32' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Alien Breed 3D',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Alien Breed 3D',
      platform: 'Commodore Amiga CD32',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Commodore Amiga CD32',
    });
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors CD32 video, title-screen, and logo requests while preserving gallery order', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Cannon Fodder Amiga CD32 video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Cannon Fodder',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Commodore Amiga CD32',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Cannon Fodder CD32 title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Cannon Fodder',
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Commodore Amiga CD32',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Cannon Fodder CD32 logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Cannon Fodder',
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Commodore Amiga CD32',
    });

    const broadResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Cannon Fodder CD32' })
      .expect(200);

    expect(broadResponse.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
  });

  it('keeps base Amiga wording distinct from CD32 and carries active CD32 follow-ups', async () => {
    const baseResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Cannon Fodder Amiga' })
      .expect(200);

    expect(baseResponse.body).toMatchObject({
      found: true,
      resolvedTitle: expect.stringMatching(/^Cannon Fodder$/i),
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(baseResponse.body.game).toMatchObject({
      platform: 'Commodore Amiga',
    });
    expect(baseResponse.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Commodore Amiga',
    });

    const cd32Response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Cannon Fodder',
        active_platform: 'Commodore Amiga CD32',
      })
      .expect(200);

    expect(cd32Response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Cannon Fodder',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(cd32Response.body.game).toMatchObject({
      platform: 'Commodore Amiga CD32',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Commodore Amiga CD32',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit MS-DOS wording to archive-only video-first media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1000 Miglia MS-DOS' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1000 Miglia',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: '1000 Miglia',
      platform: 'Microsoft MS-DOS',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MS-DOS',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors MS-DOS video and logo requests without inventing missing box art', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 11th Hour DOS video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The 11th Hour',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MS-DOS',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 11th Hour DOS logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The 11th Hour',
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft MS-DOS',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 11th Hour DOS box art' })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The 11th Hour',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
      requestedMediaType: 'Box - Front',
    });
    expect(boxResponse.body.primaryMedia?.folder).not.toBe('Box - Front');
    expect(boxResponse.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo',
    ]);
  });

  it('uses active MS-DOS platform context for bare follow-ups and lets arcade wording override it', async () => {
    const dosResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: '11th Hour',
        active_platform: 'Microsoft MS-DOS',
      })
      .expect(200);

    expect(dosResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The 11th Hour',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(dosResponse.body.game).toMatchObject({
      title: 'The 11th Hour',
      platform: 'Microsoft MS-DOS',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft MS-DOS',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit Atari ST wording to archive-only media with ST gallery ordering', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1943 - The Battle of Midway Atari ST' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1943 - The Battle of Midway',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: '1943 - The Battle of Midway',
      platform: 'Atari ST',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari ST',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Screenshot - Gameplay',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors Atari ST title-screen and gameplay-screenshot requests with readable archive titles', async () => {
    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Addams Family Atari ST title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Addams Family',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Atari ST',
    });

    const gameplayResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alien Storm Atari ST gameplay screenshot' })
      .expect(200);

    expect(gameplayResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Alien Storm',
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Gameplay',
    });
    expect(gameplayResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
      platform: 'Atari ST',
    });
  });

  it('preserves Atari ST numeric title text and keeps active ST follow-ups scoped unless arcade is named', async () => {
    const modelAliasResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 221b Baker Street Atari 1040ST' })
      .expect(200);

    expect(modelAliasResponse.body).toMatchObject({
      found: true,
      resolvedTitle: '221b Baker Street',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(modelAliasResponse.body.game).toMatchObject({
      title: '221b Baker Street',
      platform: 'Atari ST',
    });

    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Addams Family',
        active_platform: 'Atari ST',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Addams Family',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'The Addams Family',
      platform: 'Atari ST',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Atari ST',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit Apple II wording to archive-only box and logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Karateka Apple II' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Karateka',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Karateka',
      platform: 'Apple II',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Apple II',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors Apple II box and logo requests with archive-title cleanup', async () => {
    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: "show me Bard's Tale Apple II box art" })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      resolvedTitle: "The Bard's Tale",
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Apple II',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Prince of Persia Apple 2c logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Prince of Persia',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Apple II',
    });
  });

  it('preserves Apple II numeric title text and keeps active Apple II follow-ups scoped unless arcade is named', async () => {
    const modelAliasResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 221b Baker Street Apple IIe' })
      .expect(200);

    expect(modelAliasResponse.body).toMatchObject({
      found: true,
      resolvedTitle: '221b Baker Street',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(modelAliasResponse.body.game).toMatchObject({
      title: '221b Baker Street',
      platform: 'Apple II',
    });

    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: "Bard's Tale",
        active_platform: 'Apple II',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: "The Bard's Tale",
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: "The Bard's Tale",
      platform: 'Apple II',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Apple II',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit ZX Spectrum wording to archive-only media with Spectrum gallery ordering', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Knight Lore ZX Spectrum' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Knight Lore',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Knight Lore',
      platform: 'Sinclair ZX Spectrum',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sinclair ZX Spectrum',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Gameplay',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors ZX Spectrum video, title-screen, and logo requests with archive-title cleanup', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 Spectrum video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sinclair ZX Spectrum',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me La Abadia del Crimen ZX Spectrum title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'La Abadia Del Crimen',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Sinclair ZX Spectrum',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Bubble Bobble Spectrum 128K logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bubble Bobble',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Sinclair ZX Spectrum',
    });
  });

  it('keeps active ZX Spectrum follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Bubble Bobble',
        active_platform: 'Sinclair ZX Spectrum',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bubble Bobble',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Bubble Bobble',
      platform: 'Sinclair ZX Spectrum',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Sinclair ZX Spectrum',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit Amstrad CPC wording to archive-only box, video, and logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 Amstrad CPC' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: '1942',
      platform: 'Amstrad CPC',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Amstrad CPC',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors Amstrad CPC video, box, and logo requests with archive-title cleanup', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 CPC video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Amstrad CPC',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Addams Family CPC box art' })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Addams Family',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Amstrad CPC',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 3D Snooker CPC6128 logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: '3D Snooker',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Amstrad CPC',
    });
  });

  it('keeps active Amstrad CPC follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Addams Family',
        active_platform: 'Amstrad CPC',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Addams Family',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'The Addams Family',
      platform: 'Amstrad CPC',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Amstrad CPC',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit Sharp X68000 wording to archive-only video-led media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Akumajou Dracula Sharp X68000' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Akumajou Dracula',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Akumajou Dracula',
      platform: 'Sharp X68000',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sharp X68000',
    });
    expect(response.body.primaryVideo).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sharp X68000',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Box - Front',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors Sharp X68000 video, title screen, and box requests with archive-title cleanup', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me A-Jax X68000 video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'A-Jax',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sharp X68000',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Afterburner II X68K title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Afterburner II',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Sharp X68000',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 4th Unit X68000 box art' })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The 4th Unit',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sharp X68000',
    });
  });

  it('keeps active Sharp X68000 follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'A-Jax',
        active_platform: 'Sharp X68000',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'A-Jax',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'A-Jax',
      platform: 'Sharp X68000',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Sharp X68000',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit Windows 3.x wording to archive-only logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Bad Mojo Windows 3.x' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bad Mojo',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Bad Mojo',
      platform: 'Microsoft Windows 3.x',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft Windows 3.x',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual(['Clear Logo']);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors Windows 3.x logo requests and trailing-article title cleanup', async () => {
    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 3-D Ultra Pinball Windows 3.1 logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: '3-D Ultra Pinball',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft Windows 3.x',
    });

    const articleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Adventure of Hyperman Windows 3x' })
      .expect(200);

    expect(articleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Adventure of Hyperman',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(articleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft Windows 3.x',
    });
  });

  it('does not invent Windows 3.x video media for the logo-only archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Bad Mojo Windows 3.x video' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bad Mojo',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft Windows 3.x',
    });
    expect(response.body.primaryMedia.kind).not.toBe('video');
  });

  it('keeps active Windows 3.x follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Adventure of Hyperman',
        active_platform: 'Microsoft Windows 3.x',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Adventure of Hyperman',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'The Adventure of Hyperman',
      platform: 'Microsoft Windows 3.x',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft Windows 3.x',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit Future Pinball wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Black Pyramid Future Pinball box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Black Pyramid',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'Black Pyramid',
      platform: 'Future Pinball',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Future Pinball',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors FuturePinball video requests and keeps Bubble Bobble out of arcade fallback', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Bad Cats FuturePinball video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bad Cats',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(videoResponse.body.game).toMatchObject({
      title: 'Bad Cats',
      platform: 'Future Pinball',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Future Pinball',
    });

    const bubbleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Bubble Bobble Future Pinball' })
      .expect(200);

    expect(bubbleResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bubble Bobble',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(bubbleResponse.body.game).toMatchObject({
      title: 'Bubble Bobble',
      platform: 'Future Pinball',
    });
    expect(bubbleResponse.body.game.platform).not.toMatch(/Arcade/);
    expect(bubbleResponse.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Future Pinball',
    });
  });

  it('keeps active Future Pinball follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Bad Cats',
        active_platform: 'Future Pinball',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Bad Cats',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Bad Cats',
      platform: 'Future Pinball',
    });

    for (const message of ['show me Pinball FX', 'show me Visual Pinball', 'show me GOG.com pinball', 'show me PC Games pinball', 'show me DOS Box pinball', 'show me the arcade cabinet']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Future Pinball',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Future Pinball');
      expect(response.body.primaryMedia?.platform).not.toBe('Future Pinball');
      expect(response.body.preferredPlatform).not.toBe('Future Pinball');
    }
  });

  it('does not hard-lock Windows 3.x, Pinball FX, or bare pinball wording to Future Pinball', async () => {
    const windowsResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 3-D Ultra Pinball Windows 3.x' })
      .expect(200);

    expect(windowsResponse.body.game).toMatchObject({
      title: '3-D Ultra Pinball',
      platform: 'Microsoft Windows 3.x',
    });
    expect(windowsResponse.body.game.platform).not.toBe('Future Pinball');
    expect(windowsResponse.body.preferredPlatform).not.toBe('Future Pinball');

    for (const message of ['show me Pinball FX', 'pinball games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Future Pinball');
      expect(response.body.primaryMedia?.platform).not.toBe('Future Pinball');
      expect(response.body.preferredPlatform).not.toBe('Future Pinball');
    }
  });

  it('resolves explicit GOG.com wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Baldurs Gate GOG.com box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'baldurs gate',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'baldurs gate',
      platform: 'GOG.com',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'GOG.com',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Screenshot - Gameplay',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors GOG gameplay and logo requests without inventing playable metadata', async () => {
    const gameplayResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Arcanum GOG gameplay screenshot' })
      .expect(200);

    expect(gameplayResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'arcanum',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Gameplay',
    });
    expect(gameplayResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
      platform: 'GOG.com',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Beneath a Steel Sky Good Old Games logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Beneath A Steel Sky',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'GOG.com',
    });
  });

  it('keeps active GOG.com follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Arcanum',
        active_platform: 'GOG.com',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'arcanum',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'arcanum',
      platform: 'GOG.com',
    });

    for (const message of ['show me Baldurs Gate PC GAMES', 'show me Baldurs Gate Windows', 'show me Baldurs Gate DOS Box', 'show me GOG Galaxy', 'show me Steam', 'show me TeknoParrot', 'show me the arcade cabinet']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'GOG.com',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('GOG.com');
      expect(response.body.primaryMedia?.platform).not.toBe('GOG.com');
      expect(response.body.preferredPlatform).not.toBe('GOG.com');
    }
  });

  it('does not hard-lock PC Games, Windows, DOS Box, or GOG Galaxy wording to GOG.com', async () => {
    for (const message of ['show me Baldurs Gate PC GAMES', 'show me Baldurs Gate Windows', 'show me Baldurs Gate DOS Box', 'show me GOG Galaxy']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('GOG.com');
      expect(response.body.primaryMedia?.platform).not.toBe('GOG.com');
      expect(response.body.preferredPlatform).not.toBe('GOG.com');
    }
  });

  it('resolves explicit ScummVM wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me monkey ScummVM box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'monkey',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'monkey',
      platform: 'ScummVM',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'ScummVM',
    });

    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me tentacle ScummVM video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'tentacle',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'ScummVM',
    });
  });

  it('keeps active ScummVM follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'sky video',
        active_platform: 'ScummVM',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'sky',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'sky',
      platform: 'ScummVM',
    });

    for (const message of ['show me Monkey Island DOS Box', 'show me Aladdin Microsoft MS-DOS', 'show me samnmax Windows', 'show me Baldurs Gate GOG.com', 'show me Battle Fantasia TeknoParrot', 'show me SCUMM games', 'show me VM games', 'show me point and click games', 'show me LucasArts games', 'show me ScummVM launcher', 'show me arcade games', 'show me MAME games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'ScummVM',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('ScummVM');
      expect(response.body.primaryMedia?.platform).not.toBe('ScummVM');
      expect(response.body.preferredPlatform).not.toBe('ScummVM');
    }
  });

  it('does not hard-lock genre, DOS, Windows, GOG, arcade, MAME, or launcher wording to ScummVM', async () => {
    for (const message of ['show me Monkey Island DOS Box', 'show me Aladdin Microsoft MS-DOS', 'show me samnmax Windows', 'show me Baldurs Gate GOG.com', 'show me Battle Fantasia TeknoParrot', 'show me SCUMM games', 'show me VM games', 'show me point and click games', 'show me LucasArts games', 'show me ScummVM launcher', 'show me arcade games', 'show me MAME games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('ScummVM');
      expect(response.body.primaryMedia?.platform).not.toBe('ScummVM');
      expect(response.body.preferredPlatform).not.toBe('ScummVM');
    }
  });

  it('resolves explicit OpenBOR wording to archive-only video/logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me A Tale of Vengeance OpenBOR video' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'A Tale of Vengeance',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(response.body.game).toMatchObject({
      title: 'A Tale of Vengeance',
      platform: 'OpenBOR',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'OpenBOR',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo',
    ]);

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Battle Toads OpenBOR logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Battle Toads',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'OpenBOR',
    });
  });

  it('keeps active OpenBOR follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Battle Toads logo',
        active_platform: 'OpenBOR',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Battle Toads',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Battle Toads',
      platform: 'OpenBOR',
    });

    for (const message of ['show me Battle Toads arcade', 'show me Battle Toads MAME', 'show me Battle Toads Windows', 'show me Battle Toads DOS Box', 'show me Battle Toads ScummVM', 'show me BOR games', 'show me beat em up games', 'show me OpenBOR launcher']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'OpenBOR',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('OpenBOR');
      expect(response.body.primaryMedia?.platform).not.toBe('OpenBOR');
      expect(response.body.preferredPlatform).not.toBe('OpenBOR');
    }
  });

  it('does not hard-lock bare BOR, brawler, DOS, Windows, arcade, MAME, or launcher wording to OpenBOR', async () => {
    for (const message of ['show me Battle Toads arcade', 'show me Battle Toads MAME', 'show me Battle Toads Windows', 'show me Battle Toads DOS Box', 'show me Battle Toads ScummVM', 'show me BOR games', 'show me beat em up games', 'show me OpenBOR launcher']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('OpenBOR');
      expect(response.body.primaryMedia?.platform).not.toBe('OpenBOR');
      expect(response.body.preferredPlatform).not.toBe('OpenBOR');
    }
  });

  it('resolves explicit Big Fish Games wording to archive-only logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Abyss - The Wraiths of Eden Big Fish Games logo' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Abyss - The Wraiths of Eden',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(response.body.game).toMatchObject({
      title: 'Abyss - The Wraiths of Eden',
      platform: 'Big Fish Games',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Big Fish Games',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual(['Clear Logo']);

    const compactAliasResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Aloha Solitaire BigFishGames logo' })
      .expect(200);

    expect(compactAliasResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Aloha Solitaire',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(compactAliasResponse.body.primaryMedia).toMatchObject({
      folder: 'Clear Logo',
      platform: 'Big Fish Games',
    });
  });

  it('keeps active Big Fish Games follow-ups scoped unless adjacent genre or runtime wording is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Aloha Solitaire logo',
        active_platform: 'Big Fish Games',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Aloha Solitaire',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Aloha Solitaire',
      platform: 'Big Fish Games',
    });

    for (const message of ['show me fish games', 'show me fishing games', 'show me hidden object games', 'show me casual games', 'show me Big Fish launcher', 'show me Big Fish Games store', 'show me Abyss - The Wraiths of Eden Windows', 'show me Abyss - The Wraiths of Eden DOS Box', 'show me Abyss - The Wraiths of Eden GOG.com', 'show me Abyss - The Wraiths of Eden ScummVM', 'show me Abyss - The Wraiths of Eden OpenBOR', 'show me Abyss - The Wraiths of Eden TeknoParrot', 'show me Abyss - The Wraiths of Eden arcade', 'show me Abyss - The Wraiths of Eden MAME']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Big Fish Games',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Big Fish Games');
      expect(response.body.primaryMedia?.platform).not.toBe('Big Fish Games');
      expect(response.body.preferredPlatform).not.toBe('Big Fish Games');
    }
  });

  it('does not hard-lock fish, genre, store, runtime, arcade, or MAME wording to Big Fish Games', async () => {
    for (const message of ['show me fish games', 'show me fishing games', 'show me hidden object games', 'show me casual games', 'show me Big Fish launcher', 'show me Big Fish Games store', 'show me Sea Bass Fishing big fish', 'show me Abyss - The Wraiths of Eden Windows', 'show me Abyss - The Wraiths of Eden DOS Box', 'show me Abyss - The Wraiths of Eden GOG.com', 'show me Abyss - The Wraiths of Eden ScummVM', 'show me Abyss - The Wraiths of Eden OpenBOR', 'show me Abyss - The Wraiths of Eden TeknoParrot', 'show me Abyss - The Wraiths of Eden arcade', 'show me Abyss - The Wraiths of Eden MAME']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Big Fish Games');
      expect(response.body.primaryMedia?.platform).not.toBe('Big Fish Games');
      expect(response.body.preferredPlatform).not.toBe('Big Fish Games');
    }
  });

  it('resolves explicit DOS Box wording to archive-only video/logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 10th Frame DOS Box video' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '10th Frame',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(response.body.game).toMatchObject({
      title: '10th Frame',
      platform: 'DOS Box',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'DOS Box',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo',
    ]);

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Abuse DOSBox logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Abuse',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'DOS Box',
    });
  });

  it('keeps active DOS Box follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Aladdin video',
        active_platform: 'DOS Box',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Aladdin',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Aladdin',
      platform: 'DOS Box',
    });

    for (const message of ['show me Aladdin DOS', 'show me Aladdin Microsoft MS-DOS', 'show me Aladdin Windows 3.x', 'show me Aladdin PC GAMES', 'show me Aladdin GOG.com', 'show me Aladdin ScummVM', 'show me Aladdin OpenBOR', 'show me Aladdin Big Fish Games', 'show me Aladdin arcade', 'show me Aladdin MAME', 'show me DOS Box launcher']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'DOS Box',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('DOS Box');
      expect(response.body.primaryMedia?.platform).not.toBe('DOS Box');
      expect(response.body.preferredPlatform).not.toBe('DOS Box');
    }
  });

  it('does not hard-lock bare DOS, MS-DOS, Windows, PC, arcade, or launcher wording to DOS Box', async () => {
    for (const message of ['show me Aladdin DOS', 'show me Aladdin Microsoft MS-DOS', 'show me Aladdin Windows 3.x', 'show me Aladdin PC GAMES', 'show me Aladdin GOG.com', 'show me Aladdin arcade', 'show me Aladdin MAME', 'show me DOS Box launcher']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('DOS Box');
      expect(response.body.primaryMedia?.platform).not.toBe('DOS Box');
      expect(response.body.preferredPlatform).not.toBe('DOS Box');
    }
  });

  it('resolves explicit Windows wording to archive-only local media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Ben10 Windows box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Ben10',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'Ben10',
      platform: 'Windows',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Windows',
    });

    const gameplayResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Batman Arkham Asylum GOTY Edition Windows gameplay screenshot' })
      .expect(200);

    expect(gameplayResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Batman Arkham Asylum GOTY Edition',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Screenshot - Gameplay',
    });
    expect(gameplayResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
      platform: 'Windows',
    });
  });

  it('keeps active Windows follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Batman Arkham Knight title screen',
        active_platform: 'Windows',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Batman Arkham Knight',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Batman Arkham Knight',
      platform: 'Windows',
    });

    for (const message of ['show me Bad Mojo Windows 3.x', 'show me Devil May Cry 4 PC GAMES', 'show me Aladdin DOS Box', 'show me Aladdin Microsoft MS-DOS', 'show me Baldurs Gate GOG.com', 'show me Battle Fantasia TeknoParrot', 'show me ScummVM games', 'show me OpenBOR games', 'show me Big Fish Games', 'show me arcade games', 'show me MAME games', 'show me Windows launcher', 'show me Windows store']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Windows',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Windows');
      expect(response.body.primaryMedia?.platform).not.toBe('Windows');
      expect(response.body.preferredPlatform).not.toBe('Windows');
    }
  });

  it('does not hard-lock Windows 3.x, PC, DOS, GOG, arcade, MAME, launcher, or store wording to broad Windows', async () => {
    for (const message of ['show me Bad Mojo Windows 3.x', 'show me Devil May Cry 4 PC GAMES', 'show me Aladdin DOS Box', 'show me Aladdin Microsoft MS-DOS', 'show me Baldurs Gate GOG.com', 'show me Battle Fantasia TeknoParrot', 'show me arcade games', 'show me MAME games', 'show me Windows launcher', 'show me Windows store', 'show me Win games', 'show me PC games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Windows');
      expect(response.body.primaryMedia?.platform).not.toBe('Windows');
      expect(response.body.preferredPlatform).not.toBe('Windows');
    }
  });

  it('resolves explicit PC GAMES wording to archive-only local media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Devil May Cry 4 PC GAMES box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Devil May Cry 4',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'Devil May Cry 4',
      platform: 'PC GAMES',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'PC GAMES',
    });

    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Abobos Big Adventure PC GAMES video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'PC GAMES',
    });
  });

  it('keeps active PC GAMES follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'GRID gameplay screenshot',
        active_platform: 'PC GAMES',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'GRID',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'GRID',
      platform: 'PC GAMES',
    });

    for (const message of ['show me Devil May Cry 4 PC', 'show me Devil May Cry 4 Windows', 'show me Devil May Cry 4 DOS Box', 'show me Devil May Cry 4 Steam', 'show me Devil May Cry 4 PC Gun Games', 'show me PC GAMES launcher']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'PC GAMES',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('PC GAMES');
      expect(response.body.primaryMedia?.platform).not.toBe('PC GAMES');
      expect(response.body.preferredPlatform).not.toBe('PC GAMES');
    }
  });

  it('does not hard-lock bare PC, Windows, DOS Box, Steam, arcade, MAME, or PC Gun Games wording to PC GAMES', async () => {
    for (const message of ['show me Devil May Cry 4 PC', 'show me Devil May Cry 4 Windows', 'show me Devil May Cry 4 DOS Box', 'show me Devil May Cry 4 Steam', 'show me Devil May Cry 4 arcade', 'show me Devil May Cry 4 MAME', 'show me Devil May Cry 4 PC Gun Games', 'show me games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('PC GAMES');
      expect(response.body.primaryMedia?.platform).not.toBe('PC GAMES');
      expect(response.body.preferredPlatform).not.toBe('PC GAMES');
    }
  });

  it('resolves explicit TeknoParrot wording to canonical archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Blade Arcus from Shining TeknoParrot box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Blade Arcus from Shining',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(response.body.game).toMatchObject({
      title: 'Blade Arcus from Shining',
      platform: 'TeknoParrot',
      archivePlatform: 'teknoparrot',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'TeknoParrot',
    });

    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Battle Fantasia Tekno Parrot video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'TeknoParrot',
    });
  });

  it('keeps active TeknoParrot follow-ups scoped unless adjacent runtime buckets are named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Ballistics logo',
        active_platform: 'TeknoParrot',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Ballistics',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Ballistics',
      platform: 'TeknoParrot',
    });

    for (const message of ['show me Battle Fantasia arcade', 'show me Battle Fantasia MAME', 'show me Blade Arcus from Shining Windows', 'show me Blade Arcus from Shining PC GAMES', 'show me GOG.com arcade games', 'show me TeknoParrot launcher']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'TeknoParrot',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('TeknoParrot');
      expect(response.body.primaryMedia?.platform).not.toBe('TeknoParrot');
      expect(response.body.preferredPlatform).not.toBe('TeknoParrot');
    }
  });

  it('does not hard-lock generic arcade, MAME, PC, or Windows wording to TeknoParrot', async () => {
    for (const message of ['show me Battle Fantasia arcade', 'show me Battle Fantasia MAME', 'show me Blade Arcus from Shining Windows', 'show me Blade Arcus from Shining PC GAMES', 'show me arcade games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('TeknoParrot');
      expect(response.body.primaryMedia?.platform).not.toBe('TeknoParrot');
      expect(response.body.preferredPlatform).not.toBe('TeknoParrot');
    }
  });

  it('resolves explicit MSX wording to archive-only video-led media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 MSX' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: '1942',
      platform: 'Microsoft MSX',
    });
    expect(response.body.primaryVideo).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Box - Front',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors MSX video, box, and logo requests with archive-title cleanup', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Antarctic Adventure MSX video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Antarctic Adventure',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Chess Game MSX box art' })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Chess Game',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Microsoft MSX',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: "show me B.C.'s Quest for Tires MSX logo" })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft MSX',
    });
  });

  it('does not invent MSX title-screen media for the video-box-logo archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 MSX title screen' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
  });

  it('keeps active MSX follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Antarctic Adventure',
        active_platform: 'Microsoft MSX',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Antarctic Adventure',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Antarctic Adventure',
      platform: 'Microsoft MSX',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft MSX',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit MSX2 wording to archive-only video-led media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 MSX2' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: '1942',
      platform: 'Microsoft MSX2',
    });
    expect(response.body.primaryVideo).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX2',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors MSX2 video and logo requests with archive-title cleanup', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Aleste MSX2 video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Aleste',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX2',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Cockpit MSX2 logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Cockpit',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft MSX2',
    });
  });

  it('keeps explicit MSX 2 wording locked for Roman-numeral titles', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Arkanoid II Revenge of Doh MSX 2 video' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Arkanoid II - Revenge of Doh',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(response.body.game.platform).toBe('Microsoft MSX2');
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX2',
    });
  });

  it('does not invent MSX2 box media for the video-logo archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1942 MSX2 box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: '1942',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Box - Front');
    expect(response.body.contextMedia.map(item => item.folder)).not.toContain('Box - Front');
  });

  it('keeps active MSX2 follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Aleste',
        active_platform: 'Microsoft MSX2',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Aleste',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Aleste',
      platform: 'Microsoft MSX2',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft MSX2',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('resolves explicit MSX2+ wording to archive-only video-box-logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Space Manbow MSX2+' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Space Manbow',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: 'Space Manbow',
      platform: 'Microsoft MSX2+',
    });
    expect(response.body.primaryVideo).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX2+',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Box - Front',
      'Clear Logo',
    ]);
    expect(response.body.diagnostics).toMatchObject({
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
  });

  it('honors MSX2+ video, box, and logo requests with archive-title cleanup', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Space Manbow MSX2 Plus video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Space Manbow',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft MSX2+',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Space Manbow MSX 2+ box art' })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Space Manbow',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Microsoft MSX2+',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Gradius III Legends MSX2+ logo' })
      .expect(200);

    expect(logoResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Gradius III Legends',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Clear Logo',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft MSX2+',
    });
  });

  it('does not invent MSX2+ title-screen media for the video-box-logo archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Arc MSX2+ title screen' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Arc',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
    expect(response.body.contextMedia.map(item => item.folder)).not.toContain('Screenshot - Game Title');
  });

  it('keeps active MSX2+ follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Space Manbow',
        active_platform: 'Microsoft MSX2+',
      })
      .expect(200);

    expect(followUpResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Space Manbow',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(followUpResponse.body.game).toMatchObject({
      title: 'Space Manbow',
      platform: 'Microsoft MSX2+',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft MSX2+',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it.each([
    ['show me Akumajou Dracula X TurboGrafx-CD', 'Akumajou Dracula X - Chi no Rondo', 'Box - Front'],
    ['show me Akumajou Dracula X PC Engine CD', 'Akumajou Dracula X - Chi no Rondo', 'Box - Front'],
  ])('resolves explicit TurboGrafx-CD wording "%s" to archive-only media', async (message, expectedTitle, expectedFolder) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'NEC TurboGrafx-CD',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: expectedFolder,
      platform: 'NEC TurboGrafx-CD',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors TurboGrafx-CD video, title-screen, and disc requests without forcing CD-platform wording to disc', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Gate of Thunder PC Engine CD video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Gate of Thunder',
      platform: 'NEC TurboGrafx-CD',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'NEC TurboGrafx-CD',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me R-Type Complete PCE-CD title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'R-Type Complete',
      platform: 'NEC TurboGrafx-CD',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'NEC TurboGrafx-CD',
    });

    const discResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Lords of Thunder TurboDuo disc' })
      .expect(200);

    expect(discResponse.body.game).toMatchObject({
      title: 'Lords of Thunder',
      platform: 'NEC TurboGrafx-CD',
    });
    expect(discResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'NEC TurboGrafx-CD',
    });
  });

  it('keeps active TurboGrafx-CD follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Gate of Thunder',
        active_platform: 'NEC TurboGrafx-CD',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Gate of Thunder',
      platform: 'NEC TurboGrafx-CD',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'NEC TurboGrafx-CD',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it.each([
    ["Bonk's Adventure TurboGrafx-16", "Bonk's Adventure"],
    ['Blazing Lazers TG16', 'Blazing Lazers'],
    ['R-Type TG-16', 'R-Type'],
    ['Splatterhouse PC Engine', 'Splatterhouse'],
  ])('locks explicit TurboGrafx wording "%s" to the TurboGrafx-16 bundle', async (message, expectedTitle) => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: expectedTitle,
      requestedMediaFound: true,
    });
    expect(response.body.game).toMatchObject({
      title: expectedTitle,
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it('uses active TurboGrafx-16 platform context for bare Galaga follow-ups', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: "Galaga '90",
        active_platform: 'NEC TurboGrafx-16',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: "Galaga '90",
    });
    expect(response.body.game).toMatchObject({
      title: "Galaga '90",
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
  });

  it('lets explicit arcade wording override active TurboGrafx-16 platform context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'NEC TurboGrafx-16',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.game.platform).toMatch(/Arcade/);
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
    });
  });

  it('does not treat bare NEC or PCE as TurboGrafx-16 locks', async () => {
    for (const message of ['NEC Bonk', 'PCE Bonk']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('NEC TurboGrafx-16');
      expect(response.body.primaryMedia?.platform).not.toBe('NEC TurboGrafx-16');
      expect(response.body.preferredPlatform).not.toBe('NEC TurboGrafx-16');
    }
  });

  it('routes CD-family phrases to TurboGrafx-CD instead of TurboGrafx-16', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Gate of Thunder TurboGrafx-CD' })
      .expect(200);

    expect(response.body.game).toMatchObject({
      title: 'Gate of Thunder',
      platform: 'NEC TurboGrafx-CD',
    });
    expect(response.body.primaryMedia?.platform).toBe('NEC TurboGrafx-CD');
    expect(response.body.preferredPlatform).not.toBe('NEC TurboGrafx-16');
  });

  it('resolves explicit Nintendo 64 wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me GoldenEye N64' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: '007 - GoldenEye',
      platform: 'Nintendo 64',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo 64',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo 64 video, title-screen, logo, and cartridge requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Super Mario 64 Nintendo 64 video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Super Mario 64',
      platform: 'Nintendo 64',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo 64',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Legend of Zelda Ocarina of Time N64 title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'The Legend of Zelda - Ocarina of Time',
      platform: 'Nintendo 64',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Nintendo 64',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Kart 64 N64 logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Mario Kart 64',
      platform: 'Nintendo 64',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo 64',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me GoldenEye N64 cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'Nintendo 64',
    });
  });

  it('keeps active Nintendo 64 follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Mario Kart 64',
        active_platform: 'Nintendo 64',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Mario Kart 64',
      platform: 'Nintendo 64',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo 64',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat Nintendo 64 DD or bare Nintendo wording as base N64 locks', async () => {
    for (const message of ['GoldenEye Nintendo', 'GoldenEye Nintendo 64 DD', 'GoldenEye N64DD', 'GoldenEye N64 DD', 'GoldenEye 64DD', 'GoldenEye DD']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo 64');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo 64');
      expect(response.body.preferredPlatform).not.toBe('Nintendo 64');
    }
  });

  it('resolves explicit Nintendo DS wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me New Super Mario Bros Nintendo DS' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'New Super Mario Bros.',
      platform: 'Nintendo DS',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo DS',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo DS video, title-screen, logo, and cartridge requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Kart DS video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Mario Kart DS',
      platform: 'Nintendo DS',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo DS',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Legend of Zelda Phantom Hourglass NDS title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'The Legend of Zelda - Phantom Hourglass',
      platform: 'Nintendo DS',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Nintendo DS',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Pokemon Diamond DS logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Pokemon Diamond',
      platform: 'Nintendo DS',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo DS',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Kart DS cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'Nintendo DS',
    });
  });

  it('keeps active Nintendo DS follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Mario Kart',
        active_platform: 'Nintendo DS',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Mario Kart DS',
      platform: 'Nintendo DS',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo DS',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps Nintendo DS distinct from 3DS, DSiWare, bare Nintendo, and generic handheld wording', async () => {
    for (const message of ['Mario Kart Nintendo', 'Mario Kart Nintendo 3DS', 'Mario Kart 3DS', 'Mario Kart DSiWare', 'Mario Kart DSi', 'Mario Kart handheld']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo DS');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo DS');
      expect(response.body.preferredPlatform).not.toBe('Nintendo DS');
    }
  });

  it('resolves explicit Nintendo Switch wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Breath of the Wild Nintendo Switch' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'The Legend of Zelda - Breath of the Wild',
      platform: 'Nintendo Switch',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Switch',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Screenshot - Game Title',
      'Screenshot - Gameplay',
      'Cart - Front',
      'Clear Logo',
    ]);
    expect(response.body.contextMedia.map(item => item.folder)).not.toContain('Fanart - Background');
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo Switch title-screen, gameplay, cartridge, box, and logo requests', async () => {
    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Super Mario Odyssey Switch title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Super Mario Odyssey',
      platform: 'Nintendo Switch',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Nintendo Switch',
    });

    const gameplayResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Kart 8 Deluxe Switch gameplay screenshot' })
      .expect(200);

    expect(gameplayResponse.body.game).toMatchObject({
      title: 'Mario Kart 8 Deluxe',
      platform: 'Nintendo Switch',
    });
    expect(gameplayResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
      platform: 'Nintendo Switch',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Animal Crossing New Horizons Nintendo Switch cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.game).toMatchObject({
      title: 'Animal Crossing - New Horizons',
      platform: 'Nintendo Switch',
    });
    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'Nintendo Switch',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Metroid Dread Switch box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Metroid Dread',
      platform: 'Nintendo Switch',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo Switch',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Axiom Verge Nintendo Switch logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Axiom Verge',
      platform: 'Nintendo Switch',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo Switch',
    });
  });

  it('keeps active Nintendo Switch follow-ups scoped unless arcade or another platform is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Super Mario Odyssey',
        active_platform: 'Nintendo Switch',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Super Mario Odyssey',
      platform: 'Nintendo Switch',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo Switch',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);

    const wiiUResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'show me Mario Kart 8 Wii U',
        active_platform: 'Nintendo Switch',
      })
      .expect(200);

    expect(wiiUResponse.body.game?.platform).not.toBe('Nintendo Switch');
    expect(wiiUResponse.body.primaryMedia?.platform).not.toBe('Nintendo Switch');
  });

  it('keeps Nintendo Switch distinct from Switch 2, eShop, Online, bare Nintendo, handheld, and UI action wording', async () => {
    for (const message of ['Breath of the Wild Nintendo', 'Breath of the Wild Switch 2', 'Breath of the Wild Nintendo Switch 2', 'Axiom Verge eShop', 'Axiom Verge Nintendo eShop', 'Axiom Verge Switch Online', 'Axiom Verge Nintendo Switch Online', 'Mario Kart handheld', 'switch to chat', 'switch view']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Switch');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Switch');
      expect(response.body.preferredPlatform).not.toBe('Nintendo Switch');
    }
  });

  it('resolves explicit Nintendo Wii wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Wii Sports Nintendo Wii' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Wii Sports',
      platform: 'Nintendo Wii',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Wii',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo Wii video, title-screen, and disc requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Super Mario Galaxy Wii video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Super Mario Galaxy',
      platform: 'Nintendo Wii',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo Wii',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Legend of Zelda Twilight Princess Wii title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'The Legend of Zelda - Twilight Princess',
      platform: 'Nintendo Wii',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Nintendo Wii',
    });

    const discResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Metroid Prime Trilogy Wii disc' })
      .expect(200);

    expect(discResponse.body.game).toMatchObject({
      title: 'Metroid Prime Trilogy',
      platform: 'Nintendo Wii',
    });
    expect(discResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Nintendo Wii',
    });
  });

  it('keeps active Nintendo Wii follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Super Mario Galaxy',
        active_platform: 'Nintendo Wii',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Super Mario Galaxy',
      platform: 'Nintendo Wii',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo Wii',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps Nintendo Wii distinct from Wii U, WiiWare, bare Nintendo, and motion-control wording', async () => {
    for (const message of ['Wii Sports Nintendo', 'Mario Kart 8 Wii U', 'Wii Sports WiiU', 'Wii Sports WiiWare', 'Wii Sports Wii Ware', 'Wii Sports motion controls']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii');
      expect(response.body.preferredPlatform).not.toBe('Nintendo Wii');
    }
  });

  it('resolves explicit Nintendo Wii U wording to playable metadata and knowledge', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Kart 8 Wii U box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: false,
      playableMetadata: true,
      knowledgeStatus: 'found',
    });
    expect(response.body.game).toMatchObject({
      title: 'Mario Kart 8',
      platform: 'Nintendo Wii U',
      knowledgeMetadata: true,
      knowledgeSource: 'dewey_knowledge',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Wii U',
    });
  });

  it('keeps Nintendo Wii U distinct from base Wii, WiiWare, Wii U Ware, Wii U VC, and bare Nintendo', async () => {
    for (const message of ['Wii Sports Nintendo', 'Wii Sports Wii', 'World of Goo WiiWare', 'Axiom Verge Wii U Ware', 'Earthbound Wii U VC', 'Wii Sports motion controls']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii U');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii U');
      expect(response.body.preferredPlatform).not.toBe('Nintendo Wii U');
    }
  });

  it('keeps active Nintendo Wii U follow-ups scoped unless arcade or another Wii-family lane is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Mario Kart 8',
        active_platform: 'Nintendo Wii U',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Mario Kart 8',
      platform: 'Nintendo Wii U',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo Wii U',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);

    for (const message of ['show me Wii Sports Wii', 'show me World of Goo WiiWare', 'show me Axiom Verge Wii U Ware', 'show me Earthbound Wii U VC']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Nintendo Wii U',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii U');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii U');
    }
  });

  it('resolves explicit Nintendo WiiWare wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me World of Goo WiiWare' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'World of Goo',
      platform: 'Nintendo WiiWare',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo WiiWare',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo WiiWare box, video, and logo requests without inventing title screens', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alien Crush Returns Wii Ware video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Alien Crush Returns',
      platform: 'Nintendo WiiWare',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo WiiWare',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Adventure Island The Beginning Nintendo WiiWare box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Adventure Island - The Beginning',
      platform: 'Nintendo WiiWare',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo WiiWare',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 2 Fast 4 Gnomz WiiWare logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: '2 Fast 4 Gnomz',
      platform: 'Nintendo WiiWare',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo WiiWare',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Castlevania The Adventure ReBirth WiiWare title screen' })
      .expect(200);

    expect(titleResponse.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(titleResponse.body.game).toMatchObject({
      title: 'Castlevania - The Adventure ReBirth',
      platform: 'Nintendo WiiWare',
    });
    expect(titleResponse.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
  });

  it('keeps active Nintendo WiiWare follow-ups scoped unless arcade/base Wii/Wii U is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Alien Crush Returns',
        active_platform: 'Nintendo WiiWare',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Alien Crush Returns',
      platform: 'Nintendo WiiWare',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo WiiWare',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);

    for (const message of ['show me Wii Sports Wii', 'show me Mario Kart 8 Wii U']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Nintendo WiiWare',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo WiiWare');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo WiiWare');
    }
  });

  it('keeps Nintendo WiiWare distinct from Wii, Wii U, Wii U Ware, bare Nintendo, and generic Wii wording', async () => {
    for (const message of ['World of Goo Nintendo', 'World of Goo Wii', 'Mario Kart 8 Wii U', 'World of Goo Wii U Ware', 'World of Goo Wii U VC', 'World of Goo motion controls']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo WiiWare');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo WiiWare');
      expect(response.body.preferredPlatform).not.toBe('Nintendo WiiWare');
    }
  });

  it('resolves explicit Nintendo Wii U Ware wording to archive-only logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Axiom Verge Wii U Ware' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Axiom Verge',
      platform: 'Nintendo Wii U Ware',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Clear Logo',
      platform: 'Nintendo Wii U Ware',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual(['Clear Logo']);
    expect(response.body.contextMedia.map(item => item.file)).not.toContain('Empty_Genre_List-01.png');
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo Wii U Ware logo requests without inventing video or title-screen media', async () => {
    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 1001 Spikes Nintendo Wii U Ware logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: '1001 Spikes',
      platform: 'Nintendo Wii U Ware',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo Wii U Ware',
    });

    const numericLogoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 140 WiiUWare logo' })
      .expect(200);

    expect(numericLogoResponse.body.game).toMatchObject({
      title: '140',
      platform: 'Nintendo Wii U Ware',
    });
    expect(numericLogoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo Wii U Ware',
    });

    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Axiom Verge Wii U Ware video' })
      .expect(200);

    expect(videoResponse.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(videoResponse.body.game).toMatchObject({
      title: 'Axiom Verge',
      platform: 'Nintendo Wii U Ware',
    });
    expect(videoResponse.body.primaryMedia?.folder).not.toBe('Video - Snap');
    expect(videoResponse.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
  });

  it('keeps active Nintendo Wii U Ware follow-ups scoped unless arcade/base Wii/WiiWare/Wii U/VC is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: '1001 Spikes',
        active_platform: 'Nintendo Wii U Ware',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: '1001 Spikes',
      platform: 'Nintendo Wii U Ware',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo Wii U Ware',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);

    for (const message of ['show me Wii Sports Wii', 'show me World of Goo WiiWare', 'show me Mario Kart 8 Wii U', 'show me Axiom Verge Wii U VC']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Nintendo Wii U Ware',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii U Ware');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii U Ware');
    }
  });

  it('keeps Nintendo Wii U Ware distinct from Wii, WiiWare, Wii U, Wii U VC, bare Nintendo, and bare Ware', async () => {
    for (const message of ['Axiom Verge Nintendo', 'Axiom Verge Wii', 'World of Goo WiiWare', 'Axiom Verge Wii U', 'Axiom Verge Wii U VC', 'Axiom Verge Ware', 'Axiom Verge motion controls']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii U Ware');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii U Ware');
      expect(response.body.preferredPlatform).not.toBe('Nintendo Wii U Ware');
    }
  });

  it('resolves explicit Nintendo Wii U VC wording to archive-only video/logo media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Earthbound Wii U VC' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Earthbound',
      platform: 'Nintendo Wii U VC',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Video - Snap',
      platform: 'Nintendo Wii U VC',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual(['Video - Snap', 'Clear Logo']);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo Wii U VC video and logo requests without inventing box art', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Donkey Kong 64 Nintendo Wii U VC video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Donkey Kong 64',
      platform: 'Nintendo Wii U VC',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo Wii U VC',
    });

    const dsTitleVideoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Kart DS Nintendo Wii U VC video' })
      .expect(200);

    expect(dsTitleVideoResponse.body.game).toMatchObject({
      title: 'Mario Kart DS',
      platform: 'Nintendo Wii U VC',
    });
    expect(dsTitleVideoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo Wii U VC',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Adventures of Bayou Billy Wii U Virtual Console logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'The Adventures of Bayou Billy',
      platform: 'Nintendo Wii U VC',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo Wii U VC',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Earthbound Wii U VC box art' })
      .expect(200);

    expect(boxResponse.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
    });
    expect(boxResponse.body.game).toMatchObject({
      title: 'Earthbound',
      platform: 'Nintendo Wii U VC',
    });
    expect(boxResponse.body.primaryMedia?.folder).not.toBe('Box - Front');
  });

  it('keeps active Nintendo Wii U VC follow-ups scoped unless arcade/base Wii/WiiWare/Wii U Ware/Wii U is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Balloon Fight',
        active_platform: 'Nintendo Wii U VC',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Balloon Fight',
      platform: 'Nintendo Wii U VC',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo Wii U VC',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);

    for (const message of ['show me Wii Sports Wii', 'show me World of Goo WiiWare', 'show me Axiom Verge Wii U Ware', 'show me Mario Kart 8 Wii U']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({
          message,
          active_platform: 'Nintendo Wii U VC',
        })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii U VC');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii U VC');
    }
  });

  it('keeps Nintendo Wii U VC distinct from base Wii, WiiWare, Wii U Ware, Wii U, bare VC, bare Nintendo, and generic motion wording', async () => {
    for (const message of ['Earthbound Nintendo', 'Earthbound Wii', 'World of Goo WiiWare', 'Axiom Verge Wii U Ware', 'Earthbound Wii U', 'Earthbound VC', 'Earthbound Virtual Console', 'Earthbound motion controls']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Wii U VC');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Wii U VC');
      expect(response.body.preferredPlatform).not.toBe('Nintendo Wii U VC');
    }
  });

  it('resolves explicit Game Boy Color wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Pokemon Crystal Game Boy Color' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Pokemon Crystal Version',
      platform: 'Nintendo Game Boy Color',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo Game Boy Color',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Game Boy Color video, title-screen, cartridge, and gameplay screenshot requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Super Mario Bros Deluxe GBC video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Super Mario Bros. Deluxe',
      platform: 'Nintendo Game Boy Color',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo Game Boy Color',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Tetris DX Game Boy Color title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Tetris DX',
      platform: 'Nintendo Game Boy Color',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Nintendo Game Boy Color',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Wario Land 3 GBC cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'Nintendo Game Boy Color',
    });

    const gameplayResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Zelda Oracle of Ages Game Boy Color gameplay screenshot' })
      .expect(200);

    expect(gameplayResponse.body.game).toMatchObject({
      title: 'The Legend of Zelda - Oracle of Ages',
      platform: 'Nintendo Game Boy Color',
    });
    expect(gameplayResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
      platform: 'Nintendo Game Boy Color',
    });
  });

  it('keeps active Game Boy Color follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Wario Land 3',
        active_platform: 'Nintendo Game Boy Color',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Wario Land 3',
      platform: 'Nintendo Game Boy Color',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo Game Boy Color',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps Game Boy Color distinct from GB, GBA, bare Nintendo, bare Color, and handheld wording', async () => {
    for (const message of ['Pokemon Crystal Nintendo', 'Pokemon Crystal color', 'Pokemon Crystal handheld', '1942 Game Boy', '1942 GB', '1942 Game Boy Advance', '1942 GBA']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Nintendo Game Boy Color');
      expect(response.body.primaryMedia?.platform).not.toBe('Nintendo Game Boy Color');
      expect(response.body.preferredPlatform).not.toBe('Nintendo Game Boy Color');
    }
  });

  it('resolves explicit Nintendo 64 DD wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me F-Zero X Expansion Kit Nintendo 64 DD' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'F-Zero X Expansion Kit',
      platform: 'Nintendo 64 DD',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Nintendo 64 DD',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Nintendo 64 DD video, logo, and natural-title box requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mario Artist Paint Studio N64DD video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Mario Artist Paint Studio',
      platform: 'Nintendo 64 DD',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Nintendo 64 DD',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me SimCity 64 64DD logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Sim City 64',
      platform: 'Nintendo 64 DD',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Nintendo 64 DD',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Doshin the Giant N64 Disk Drive box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Kyojin no Doshin',
      platform: 'Nintendo 64 DD',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo 64 DD',
    });

    const diskTitleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me RandnetDD Disk N64DD' })
      .expect(200);

    expect(diskTitleResponse.body.game).toMatchObject({
      title: 'RandnetDD Disk',
      platform: 'Nintendo 64 DD',
    });
    expect(diskTitleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo 64 DD',
    });
    expect(diskTitleResponse.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
  });

  it('does not invent Nintendo 64 DD title-screen media for the box-video-logo archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me F-Zero X Expansion Kit N64DD title screen' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'F-Zero X Expansion Kit',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: false,
      requestedMediaType: 'Screenshot - Game Title',
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
  });

  it('keeps active Nintendo 64 DD follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'SimCity 64',
        active_platform: 'Nintendo 64 DD',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Sim City 64',
      platform: 'Nintendo 64 DD',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Nintendo 64 DD',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps Nintendo 64 DD distinct from base N64 and unsafe family wording', async () => {
    const baseResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me GoldenEye N64' })
      .expect(200);

    expect(baseResponse.body.game).toMatchObject({
      title: '007 - GoldenEye',
      platform: 'Nintendo 64',
    });

    for (const message of ['F-Zero X Expansion Kit Nintendo', 'F-Zero X Expansion Kit DD', 'F-Zero X Expansion Kit Disk Drive']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.preferredPlatform).not.toBe('Nintendo 64 DD');
    }
  });

  it('resolves explicit Sega CD wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Sonic CD Sega CD' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Sonic CD',
      platform: 'Sega CD',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega CD',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Sega CD video, title-screen, and disc requests without treating platform CD as disc intent', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Batman Returns Mega CD video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Batman Returns',
      platform: 'Sega CD',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sega CD',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Ecco the Dolphin Sega-CD title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Ecco the Dolphin',
      platform: 'Sega CD',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Sega CD',
    });

    const discResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Iron Helix Sega CD disc' })
      .expect(200);

    expect(discResponse.body.game).toMatchObject({
      title: 'Iron Helix',
      platform: 'Sega CD',
    });
    expect(discResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Sega CD',
    });
  });

  it('keeps active Sega CD follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Batman Returns',
        active_platform: 'Sega CD',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Batman Returns',
      platform: 'Sega CD',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Sega CD',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps Sega CD separate from Genesis and adjacent Sega-family wording', async () => {
    const genesisResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Sonic the Hedgehog Genesis' })
      .expect(200);

    expect(genesisResponse.body.game).toMatchObject({
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis',
    });
    expect(genesisResponse.body.primaryMedia?.platform).not.toBe('Sega CD');

    for (const message of ['Sonic Sega', 'Sonic Mega Drive', 'Sonic Master System', 'Sonic Game Gear', 'Sonic 32X', 'Sonic CDX']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Sega CD');
      expect(response.body.primaryMedia?.platform).not.toBe('Sega CD');
      expect(response.body.preferredPlatform).not.toBe('Sega CD');
    }
  });

  it('resolves explicit Sega Saturn wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me NiGHTS into Dreams Sega Saturn' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'NiGHTS into Dreams',
      platform: 'Sega Saturn',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Saturn',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Sega Saturn video, title-screen, box, and logo requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Panzer Dragoon Saturn video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Panzer Dragoon',
      platform: 'Sega Saturn',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sega Saturn',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Virtua Fighter 2 Saturn title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Virtua Fighter 2',
      platform: 'Sega Saturn',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Sega Saturn',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Daytona USA Sega Saturn box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Daytona USA',
      platform: 'Sega Saturn',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Saturn',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Guardian Heroes Saturn logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Guardian Heroes',
      platform: 'Sega Saturn',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Sega Saturn',
    });
  });

  it('keeps active Sega Saturn follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Panzer Dragoon',
        active_platform: 'Sega Saturn',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Panzer Dragoon',
      platform: 'Sega Saturn',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Sega Saturn',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Sega-family wording as Saturn locks', async () => {
    for (const message of ['Panzer Dragoon Sega', 'Panzer Dragoon SS', 'Panzer Dragoon Sega CD', 'Panzer Dragoon Genesis', 'Panzer Dragoon Mega Drive', 'Panzer Dragoon Dreamcast', 'Panzer Dragoon 32X', 'Panzer Dragoon ST-V', 'Panzer Dragoon Saturn Gun Games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Sega Saturn');
      expect(response.body.primaryMedia?.platform).not.toBe('Sega Saturn');
      expect(response.body.preferredPlatform).not.toBe('Sega Saturn');
    }
  });

  it('resolves explicit Atari Jaguar wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alien vs Predator Atari Jaguar' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Alien vs Predator',
      platform: 'Atari Jaguar',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Atari Jaguar',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Atari Jaguar video, title-screen, cartridge, and box requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Tempest 2000 Jaguar video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Tempest 2000',
      platform: 'Atari Jaguar',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Atari Jaguar',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Rayman Jaguar title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Rayman',
      platform: 'Atari Jaguar',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Atari Jaguar',
    });

    const cartResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Doom Atari Jaguar cartridge' })
      .expect(200);

    expect(cartResponse.body.game).toMatchObject({
      title: 'Doom',
      platform: 'Atari Jaguar',
    });
    expect(cartResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'Atari Jaguar',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alien vs Predator Jaguar box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Alien vs Predator',
      platform: 'Atari Jaguar',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Atari Jaguar',
    });
  });

  it('keeps active Atari Jaguar follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Tempest 2000 video',
        active_platform: 'Atari Jaguar',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Tempest 2000',
      platform: 'Atari Jaguar',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Atari Jaguar',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Jaguar wording as base Atari Jaguar locks', async () => {
    for (const message of ['show me Jaguar CD games', 'show me Atari Jaguar CD games', 'show me Jaguar XJ220', 'show me Atari games', 'show me Jaguar animal photos']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Atari Jaguar');
      expect(response.body.primaryMedia?.platform).not.toBe('Atari Jaguar');
      expect(response.body.preferredPlatform).not.toBe('Atari Jaguar');
    }
  });

  it('resolves explicit Panasonic 3DO wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alone in the Dark Panasonic 3DO' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Alone in the Dark',
      platform: 'Panasonic 3DO',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Panasonic 3DO',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Panasonic 3DO video, logo, box, and multi-disc title requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Road Rash 3DO video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Road Rash',
      platform: 'Panasonic 3DO',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Panasonic 3DO',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Gex 3DO logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Gex',
      platform: 'Panasonic 3DO',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Panasonic 3DO',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me BattleSport Panasonic 3DO box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'BattleSport',
      platform: 'Panasonic 3DO',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Panasonic 3DO',
    });

    const discTitleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Brain Dead 13 3DO' })
      .expect(200);

    expect(discTitleResponse.body.game).toMatchObject({
      title: 'Brain Dead 13 Starring Fritz',
      platform: 'Panasonic 3DO',
    });
    expect(discTitleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Panasonic 3DO',
    });
  });

  it('does not invent Panasonic 3DO title-screen media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alone in the Dark 3DO title screen' })
      .expect(200);

    expect(response.body.game).toMatchObject({
      title: 'Alone in the Dark',
      platform: 'Panasonic 3DO',
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
    expect(response.body.contextMedia.map(item => item.folder)).not.toContain('Screenshot - Game Title');
  });

  it('keeps active Panasonic 3DO follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Road Rash video',
        active_platform: 'Panasonic 3DO',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Road Rash',
      platform: 'Panasonic 3DO',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Panasonic 3DO',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent 3DO-family wording as base Panasonic 3DO locks', async () => {
    for (const message of ['show me Panasonic games', 'show me 3DO M2 games', 'show me Panasonic M2 games', 'show me M2 games', 'show me FZ-1 games', 'show me 3DO Company history']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Panasonic 3DO');
      expect(response.body.primaryMedia?.platform).not.toBe('Panasonic 3DO');
      expect(response.body.preferredPlatform).not.toBe('Panasonic 3DO');
    }
  });

  it('resolves explicit Tandy CoCo wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Dungeons of Daggorath Tandy TRS-80 Color Computer' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Dungeons of Daggorath',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Tandy CoCo video, title-screen, logo, and trailing-article requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Dungeons of Daggorath TRS-80 CoCo video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Dungeons of Daggorath',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Tandy TRS-80 Color Computer',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Mega-Bug Tandy CoCo title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Mega-Bug',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Tandy TRS-80 Color Computer',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Zaxxon TRS-80 Color Computer logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Zaxxon',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Tandy TRS-80 Color Computer',
    });

    const articleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Black Sanctum Tandy Color Computer logo' })
      .expect(200);

    expect(articleResponse.body.game).toMatchObject({
      title: 'The Black Sanctum',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(articleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Tandy TRS-80 Color Computer',
    });
  });

  it('does not invent Tandy CoCo box art for the logo-heavy archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Dungeons of Daggorath Tandy CoCo box art' })
      .expect(200);

    expect(response.body.game).toMatchObject({
      title: 'Dungeons of Daggorath',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Box - Front');
    expect(response.body.contextMedia.map(item => item.folder)).not.toContain('Box - Front');
  });

  it('keeps active Tandy CoCo follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Frogger video',
        active_platform: 'Tandy TRS-80 Color Computer',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Frogger',
      platform: 'Tandy TRS-80 Color Computer',
    });
    expect(followUpResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Tandy TRS-80 Color Computer',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Tandy TRS-80 Color Computer',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Tandy, CoCo, TRS-80, or Dragon wording as Color Computer locks', async () => {
    for (const message of ['show me Tandy games', 'show me TRS-80 games', 'show me CoCo games', 'show me CoCo 2 games', 'show me TRS-80 Model III games', 'show me Dragon 32 games', 'show me Radio Shack games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Tandy TRS-80 Color Computer');
      expect(response.body.primaryMedia?.platform).not.toBe('Tandy TRS-80 Color Computer');
      expect(response.body.preferredPlatform).not.toBe('Tandy TRS-80 Color Computer');
    }
  });

  it('resolves explicit Microsoft Xbox wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Halo 2 Xbox' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Halo 2',
      platform: 'Microsoft Xbox',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Microsoft Xbox',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Microsoft Xbox video, title-screen, box, and logo requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Fable Microsoft Xbox video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Fable',
      platform: 'Microsoft Xbox',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Microsoft Xbox',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Ninja Gaiden Original Xbox title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Ninja Gaiden',
      platform: 'Microsoft Xbox',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Microsoft Xbox',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Project Gotham Racing Xbox box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Project Gotham Racing',
      platform: 'Microsoft Xbox',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Microsoft Xbox',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Halo Combat Evolved Xbox logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Halo - Combat Evolved',
      platform: 'Microsoft Xbox',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft Xbox',
    });
  });

  it('keeps active Microsoft Xbox follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Fable',
        active_platform: 'Microsoft Xbox',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Fable',
      platform: 'Microsoft Xbox',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft Xbox',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Xbox-family wording as base Xbox locks', async () => {
    for (const message of ['Halo 2 Microsoft', 'Halo 2 Xbox 360', 'Halo 2 X360', 'Halo 2 Xbox One', 'Halo 2 Xbox Series', 'Halo 2 Xbox Live Arcade', 'Halo 2 XBLA']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Microsoft Xbox');
      expect(response.body.primaryMedia?.platform).not.toBe('Microsoft Xbox');
      expect(response.body.preferredPlatform).not.toBe('Microsoft Xbox');
    }
  });

  it('resolves explicit Microsoft Xbox 360 wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Halo 3 Xbox 360' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Halo 3',
      platform: 'Microsoft Xbox 360',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Microsoft Xbox 360',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Microsoft Xbox 360 title-screen, disc, gameplay, box, and logo requests', async () => {
    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Halo Reach X360 title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Halo Reach',
      platform: 'Microsoft Xbox 360',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Microsoft Xbox 360',
    });

    const discResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Gears of War 3 Microsoft Xbox 360 disc' })
      .expect(200);

    expect(discResponse.body.game).toMatchObject({
      title: 'Gears of War 3',
      platform: 'Microsoft Xbox 360',
    });
    expect(discResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Disc',
      platform: 'Microsoft Xbox 360',
    });

    const gameplayResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Red Dead Redemption Xbox360 gameplay screenshot' })
      .expect(200);

    expect(gameplayResponse.body.game).toMatchObject({
      title: 'Red Dead Redemption',
      platform: 'Microsoft Xbox 360',
    });
    expect(gameplayResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Gameplay',
      platform: 'Microsoft Xbox 360',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Project Gotham Racing 4 Xbox 360 box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Project Gotham Racing 4',
      platform: 'Microsoft Xbox 360',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Microsoft Xbox 360',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Dante\'s Inferno Xbox 360 logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Dante\'s Inferno',
      platform: 'Microsoft Xbox 360',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Microsoft Xbox 360',
    });
  });

  it('does not invent Microsoft Xbox 360 video media for the box-title-disc-logo archive', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Halo 3 Xbox 360 video' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaType: 'Gameplay Video',
      requestedMediaFound: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Halo 3',
      platform: 'Microsoft Xbox 360',
    });
    expect(response.body.primaryMedia?.folder).not.toBe('Video - Snap');
    expect(response.body.contextMedia.map(item => item.folder)).not.toContain('Video - Snap');
  });

  it('keeps active Microsoft Xbox 360 follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Halo Reach',
        active_platform: 'Microsoft Xbox 360',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Halo Reach',
      platform: 'Microsoft Xbox 360',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Microsoft Xbox 360',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps Xbox 360 separate from base Xbox and adjacent Xbox-family wording', async () => {
    const baseXboxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Halo 2 Xbox' })
      .expect(200);

    expect(baseXboxResponse.body.game).toMatchObject({
      title: 'Halo 2',
      platform: 'Microsoft Xbox',
    });
    expect(baseXboxResponse.body.primaryMedia?.platform).not.toBe('Microsoft Xbox 360');

    for (const message of ['Halo 3 Microsoft', 'Halo 3 Xbox', 'Halo 3 Original Xbox', 'Halo 3 Xbox Classic', 'Halo 3 Xbox One', 'Halo 3 Xbox Series', 'Halo 3 Xbox Live Arcade', 'Halo 3 XBLA', 'Halo 3 360']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Microsoft Xbox 360');
      expect(response.body.primaryMedia?.platform).not.toBe('Microsoft Xbox 360');
      expect(response.body.preferredPlatform).not.toBe('Microsoft Xbox 360');
    }
  });

  it('resolves explicit Master System wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Alex Kidd in Miracle World Master System' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Alex Kidd in Miracle World',
      platform: 'Sega Master System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Master System',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Master System video, title-screen, box, and logo requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Phantasy Star SMS video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Phantasy Star',
      platform: 'Sega Master System',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sega Master System',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Wonder Boy III Master System title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: "Wonder Boy III - The Dragon's Trap",
      platform: 'Sega Master System',
    });
    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'Sega Master System',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Addams Family Sega Master System box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'The Addams Family',
      platform: 'Sega Master System',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Master System',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me 20 em 1 Master System logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: '20 em 1',
      platform: 'Sega Master System',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Sega Master System',
    });
  });

  it('keeps active Master System follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Phantasy Star',
        active_platform: 'Sega Master System',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Phantasy Star',
      platform: 'Sega Master System',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Sega Master System',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Sega-family wording as Master System locks', async () => {
    for (const message of ['Sega Alex Kidd', 'Mark III Alex Kidd', 'Alex Kidd Game Gear', 'Alex Kidd Sega CD', 'Alex Kidd Master System Gun Games']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Sega Master System');
      expect(response.body.primaryMedia?.platform).not.toBe('Sega Master System');
      expect(response.body.preferredPlatform).not.toBe('Sega Master System');
    }
  });

  it('resolves explicit Game Gear wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Sonic the Hedgehog Game Gear' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Sonic The Hedgehog',
      platform: 'Sega Game Gear',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Game Gear',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Game Gear video, box, and logo requests without inventing title screens', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Shinobi Sega Game Gear video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Shinobi',
      platform: 'Sega Game Gear',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Sega Game Gear',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Addams Family Game Gear box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'The Addams Family',
      platform: 'Sega Game Gear',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Sega Game Gear',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Sonic Chaos Game Gear logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Sonic Chaos',
      platform: 'Sega Game Gear',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Sega Game Gear',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Sonic Chaos Game Gear title screen' })
      .expect(200);

    expect(titleResponse.body.game).toMatchObject({
      title: 'Sonic Chaos',
      platform: 'Sega Game Gear',
    });
    expect(titleResponse.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
  });

  it('keeps active Game Gear follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Sonic Chaos',
        active_platform: 'Sega Game Gear',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Sonic Chaos',
      platform: 'Sega Game Gear',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Sega Game Gear',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat unsafe Sega-family wording as Game Gear locks', async () => {
    for (const message of ['Sega Sonic', 'Sonic GG', 'Sonic Genesis', 'Sonic Mega Drive', 'Sonic Master System', 'Sonic Sega CD', 'Sonic Mega CD']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Sega Game Gear');
      expect(response.body.primaryMedia?.platform).not.toBe('Sega Game Gear');
      expect(response.body.preferredPlatform).not.toBe('Sega Game Gear');
    }
  });

  it('resolves explicit ColecoVision wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Donkey Kong ColecoVision' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Donkey Kong',
      platform: 'ColecoVision',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'ColecoVision',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors ColecoVision video, title-screen, cartridge, marquee, box, and logo requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Zaxxon Coleco Vision video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Zaxxon',
      platform: 'ColecoVision',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'ColecoVision',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Q*bert ColecoVision title screen' })
      .expect(200);

    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'ColecoVision',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Venture ColecoVision cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.game).toMatchObject({
      title: 'Venture',
      platform: 'ColecoVision',
    });
    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'ColecoVision',
    });

    const marqueeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Venture ColecoVision marquee' })
      .expect(200);

    expect(marqueeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Arcade - Marquee',
      platform: 'ColecoVision',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Dam Busters ColecoVision box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'The Dam Busters',
      platform: 'ColecoVision',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'ColecoVision',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Donkey Kong ColecoVision logo' })
      .expect(200);

    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'ColecoVision',
    });
  });

  it('keeps active ColecoVision follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Zaxxon',
        active_platform: 'ColecoVision',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Zaxxon',
      platform: 'ColecoVision',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'ColecoVision',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Coleco-family wording as ColecoVision locks', async () => {
    for (const message of ['Donkey Kong Coleco', 'Donkey Kong Coleco ADAM', 'Donkey Kong ADAM', 'Donkey Kong Coleco Telstar', 'Donkey Kong Telstar']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('ColecoVision');
      expect(response.body.primaryMedia?.platform).not.toBe('ColecoVision');
      expect(response.body.preferredPlatform).not.toBe('ColecoVision');
    }
  });

  it('resolves explicit Mattel Intellivision wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Astrosmash Intellivision' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Astrosmash',
      platform: 'Mattel Intellivision',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Mattel Intellivision',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors Intellivision video, logo, and box requests without inventing title screens', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Advanced D&D Treasure of Tarmin Mattel Intellivision video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Advanced D&D - Treasure of Tarmin',
      platform: 'Mattel Intellivision',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'Mattel Intellivision',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me B-17 Bomber Intellivision logo' })
      .expect(200);

    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'Mattel Intellivision',
    });

    const boxResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Q*bert Intellivision box art' })
      .expect(200);

    expect(boxResponse.body.game).toMatchObject({
      title: 'Q*bert',
      platform: 'Mattel Intellivision',
    });
    expect(boxResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Mattel Intellivision',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Astrosmash Intellivision title screen' })
      .expect(200);

    expect(titleResponse.body.requestedMediaFound).toBe(false);
    expect(titleResponse.body.primaryMedia?.folder).not.toBe('Screenshot - Game Title');
    expect(titleResponse.body.contextMedia.map(item => item.folder)).not.toContain('Screenshot - Game Title');
  });

  it('keeps active Intellivision follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'B-17 Bomber logo',
        active_platform: 'Mattel Intellivision',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'B-17 Bomber',
      platform: 'Mattel Intellivision',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'Mattel Intellivision',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent Intellivision-family wording as Intellivision locks', async () => {
    for (const message of ['Astrosmash Mattel', 'Astrosmash INTV', 'Astrosmash M Network', 'Astrosmash Intellivision Amico', 'Astrosmash Amico', 'Astrosmash Intellivision Flashback', 'Astrosmash Intellivision Lives']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('Mattel Intellivision');
      expect(response.body.primaryMedia?.platform).not.toBe('Mattel Intellivision');
      expect(response.body.preferredPlatform).not.toBe('Mattel Intellivision');
    }
  });

  it('resolves explicit WonderSwan wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Gunpey WonderSwan' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'GunPey',
      platform: 'WonderSwan',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'WonderSwan',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors WonderSwan video, title-screen, cartridge, marquee, and logo requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Klonoa Moonlight Museum Bandai WonderSwan video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Kaze no Klonoa - Moonlight Museum',
      platform: 'WonderSwan',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'WonderSwan',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Rockman & Forte Wonder Swan title screen' })
      .expect(200);

    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'WonderSwan',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Makaimura WonderSwan cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.game).toMatchObject({
      title: 'Makaimura',
      platform: 'WonderSwan',
    });
    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'WonderSwan',
    });

    const marqueeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Makaimura WonderSwan marquee' })
      .expect(200);

    expect(marqueeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Arcade - Marquee',
      platform: 'WonderSwan',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Chocobo WonderSwan logo' })
      .expect(200);

    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'WonderSwan',
    });
  });

  it('resolves explicit WonderSwan Color wording to archive-only media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Final Fantasy WonderSwan Color' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.game).toMatchObject({
      title: 'Final Fantasy',
      platform: 'WonderSwan Color',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'WonderSwan Color',
    });
    expect(response.body.contextMedia.map(item => item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ]);
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
  });

  it('honors WonderSwan Color video, title-screen, logo, cartridge, and marquee requests', async () => {
    const videoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Dicing Knight WSC video' })
      .expect(200);

    expect(videoResponse.body.game).toMatchObject({
      title: 'Dicing Knight',
      platform: 'WonderSwan Color',
    });
    expect(videoResponse.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'Video - Snap',
      platform: 'WonderSwan Color',
    });

    const titleResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Golden Axe Wonder Swan Color title screen' })
      .expect(200);

    expect(titleResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Screenshot - Game Title',
      platform: 'WonderSwan Color',
    });

    const logoResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Digital Monster Card Game Bandai WonderSwan Color logo' })
      .expect(200);

    expect(logoResponse.body.game).toMatchObject({
      title: 'Digital Monster Card Game',
      platform: 'WonderSwan Color',
    });
    expect(logoResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Clear Logo',
      platform: 'WonderSwan Color',
    });

    const cartridgeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Blue Wing Blitz WSC cartridge' })
      .expect(200);

    expect(cartridgeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Cart - Front',
      platform: 'WonderSwan Color',
    });

    const marqueeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me Blue Wing Blitz WonderSwan Color marquee' })
      .expect(200);

    expect(marqueeResponse.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Arcade - Marquee',
      platform: 'WonderSwan Color',
    });
  });

  it('keeps active WonderSwan follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Klonoa Moonlight Museum',
        active_platform: 'WonderSwan',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Kaze no Klonoa - Moonlight Museum',
      platform: 'WonderSwan',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'WonderSwan',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('keeps active WonderSwan Color follow-ups scoped unless arcade is named', async () => {
    const followUpResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Golden Axe',
        active_platform: 'WonderSwan Color',
      })
      .expect(200);

    expect(followUpResponse.body.game).toMatchObject({
      title: 'Golden Axe',
      platform: 'WonderSwan Color',
    });

    const arcadeResponse = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'Show me the Galaga arcade cabinet',
        active_platform: 'WonderSwan Color',
      })
      .expect(200);

    expect(arcadeResponse.body).toMatchObject({
      found: true,
      resolvedTitle: 'Galaga',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(arcadeResponse.body.game.platform).toMatch(/Arcade/);
  });

  it('does not treat adjacent WonderSwan-family wording as base WonderSwan locks', async () => {
    for (const message of ['Gunpey WS', 'Gunpey WSC', 'Gunpey WonderSwan Color', 'Gunpey Wonder Swan Color', 'Gunpey Bandai WonderSwan Color', 'Gunpey SwanCrystal', 'Gunpey Swan Crystal', 'Gunpey Bandai']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('WonderSwan');
      expect(response.body.primaryMedia?.platform).not.toBe('WonderSwan');
      expect(response.body.preferredPlatform).not.toBe('WonderSwan');
    }
  });

  it('does not treat unsafe WonderSwan-family wording as Color locks', async () => {
    for (const message of ['Final Fantasy WS', 'Final Fantasy SwanCrystal', 'Final Fantasy Swan Crystal', 'Final Fantasy Bandai']) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(response.body.game?.platform).not.toBe('WonderSwan Color');
      expect(response.body.primaryMedia?.platform).not.toBe('WonderSwan Color');
      expect(response.body.preferredPlatform).not.toBe('WonderSwan Color');
    }
  });

  it('does not fall back to arcade when a requested TurboGrafx title is missing there', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Street Fighter TurboGrafx-16' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: false,
      catalogStatus: 'platform_mismatch',
      preferredPlatform: 'NEC TurboGrafx-16',
    });
    expect([
      'exact_or_alias_preferred_platform_miss',
      'title_regex_preferred_platform_miss',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it('keeps missing TurboGrafx manuals diagnostic-only', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: "Devil's Crush: Naxat Pinball TG16" })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: "Devil's Crush: Naxat Pinball",
    });
    expect(response.body.game).toMatchObject({
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'missing',
    });
  });

  it('returns NES Zelda box art with video and manual context media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Legends of Zelda NES' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'The Legend of Zelda',
      requestedTitle: 'zelda',
      matchStrategy: 'title_regex_preferred_platform',
    });
    expect(response.body.game).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      selectedVideoFilename: 'The Legend of Zelda-01.mp4',
    });
    expect(response.body.manuals[0]).toMatchObject({
      kind: 'manual',
      folder: 'Manual',
      sourceTree: 'launchbox_manuals',
    });
    expect(response.body.primaryManual.url).toContain('/api/launchbox/manual/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda.pdf');
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(response.body.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
    expect(response.body.contextMedia[1]).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
    });
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
      manifestHit: true,
      selectedVideoFilename: 'The Legend of Zelda-01.mp4',
    });
  });

  it('returns full NES media bundles for representative concrete title turns', async () => {
    const cases = [
      ['Super Mario 3 NES', 'Super Mario Bros. 3', 'found'],
      ['Super Mario Bros. 3 NES', 'Super Mario Bros. 3', 'found'],
      ['I would like to see family fitness stadium events', 'Stadium Events', 'found'],
      ['I would like to see Little Samson please', 'Little Samson', 'found'],
      ['I would like to see Panic Restaurant', 'Panic Restaurant', 'found'],
      ['DuckTales', 'DuckTales', 'found'],
      ['Cheetah-Man 2', 'Cheetahmen II', 'missing'],
      ['Cheetah-Man 2 NES', 'Cheetahmen II', 'missing'],
      ['How about this one, Cheetah-Man 2?', 'Cheetahmen II', 'missing'],
    ];

    for (const [message, expectedTitle, expectedManualStatus] of cases) {
      const response = await request(app)
        .post('/api/dewey/resolve')
        .send({ message })
        .expect(200);

      expect(global.fetch).not.toHaveBeenCalled();
      expect(response.body).toMatchObject({
        found: true,
        resolvedTitle: expectedTitle,
      });
      expect(response.body.game).toMatchObject({
        title: expectedTitle,
        platform: 'Nintendo Entertainment System',
      });
      expect(response.body.primaryMedia).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
        platform: 'Nintendo Entertainment System',
      });
      expect(response.body.videos[0]).toMatchObject({
        kind: 'video',
        platform: 'Nintendo Entertainment System',
      });
      expect(response.body.contextMedia[0]).toMatchObject({
        kind: 'image',
        folder: 'Box - Front',
      });
      expect(response.body.contextMedia.map(item => item.kind)).toContain('video');
      expect(response.body.diagnostics).toMatchObject({
        manualStatus: expectedManualStatus,
      });
      if (expectedManualStatus === 'found') {
        expect(response.body.contextMedia.map(item => item.kind)).toContain('manual');
        expect(response.body.manuals[0]).toMatchObject({
          kind: 'manual',
          folder: 'Manual',
          sourceTree: 'launchbox_manuals',
        });
        expect(response.body.primaryManual).toMatchObject({
          kind: 'manual',
          folder: 'Manual',
        });
      } else {
        expect(response.body.contextMedia.map(item => item.kind)).not.toContain('manual');
        expect(response.body.manuals).toEqual([]);
        expect(response.body.primaryManual).toBeNull();
      }
    }
  });

  it('keeps explicit NES gameplay requests video-primary while returning box and manual context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me gameplay of Little Samson NES' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Little Samson',
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(response.body.game).toMatchObject({
      title: 'Little Samson',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      platform: 'Nintendo Entertainment System',
    });
    expect(response.body.contextMedia[0]).toMatchObject({
      kind: 'image',
      folder: 'Box - Front',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video', 'manual']));
    expect(response.body.primaryManual).toMatchObject({
      kind: 'manual',
      folder: 'Manual',
    });
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'found',
    });
  });

  it('honors platform plus title wording before duplicate arcade defaults', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Sega Genesis Sonic the Hedgehog' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Sonic the Hedgehog',
      requestedTitle: 'sonic the hedgehog',
    });
    expect([
      'exact_or_alias_preferred_platform',
      'title_regex_preferred_platform',
    ]).toContain(response.body.matchStrategy);
    expect(response.body.game).toMatchObject({
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      platform: 'Sega Genesis',
    });
    expect(response.body.videos[0]).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      platform: 'Sega Genesis',
    });
    expect(response.body.contextMedia.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
    expect(response.body.manuals).toEqual([]);
    expect(response.body.primaryManual).toBeNull();
    expect(response.body.diagnostics).toMatchObject({
      manualStatus: 'missing',
    });
  });

  it('resolves yes follow-up control-panel offers through active subject context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'yes',
        active_title: 'Street Fighter II: The World Warrior',
        active_platform: 'Arcade MAME',
        active_visual_intent: 'control panel',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Street Fighter II: The World Warrior',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Control Panel',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Control Panel',
      platform: 'Arcade MAME',
    });
  });

  it('resolves yes-absolutely cabinet offers through active Robotron context', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'yes absolutely',
        active_title: 'Robotron: 2084',
        active_platform: 'Arcade MAME',
        active_visual_intent: 'cabinet',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: 'Robotron: 2084',
      requestedMediaFound: true,
      requestedMediaType: 'Arcade - Cabinet',
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Arcade - Cabinet',
      platform: 'Arcade MAME',
    });
  });

  it('returns Dewey artwork-only media as local archive evidence without playable metadata', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me NES Artwork Only Quest box art' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      source: 'dewey_artwork',
      sourceTree: 'dewey_artwork',
      mediaSourceTree: 'dewey_artwork',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
      requestedMediaFound: true,
      requestedMediaType: 'Box - Front',
      matchStrategy: 'dewey_artwork_media_only',
      webFallbackAttempted: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'Artwork Only Quest',
      platform: 'Nintendo Entertainment System',
      mediaOnlyArchiveMatch: true,
      playableMetadata: false,
    });
    expect(response.body.primaryMedia).toMatchObject({
      folder: 'Box - Front',
      sourceTree: 'dewey_artwork',
    });
  });

  it('does not resolve generic history wording to a colon-prefixed title', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: "I'm looking for some history on an arcade cabinet" })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: false,
      game: null,
      images: [],
      source: 'none',
      matchStrategy: 'none',
      webFallbackAttempted: false,
      webFallbackStatus: 'not_attempted',
    });
    expect(response.body.primaryMedia).toBeNull();
  });

  it('keeps the explicit full colon title resolvable', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me History: Ice Road Truckers' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedTitle: 'history ice road truckers',
      resolvedTitle: 'History: Ice Road Truckers',
      closestMatchUsed: false,
    });
    expect(response.body.game).toMatchObject({
      title: 'History: Ice Road Truckers',
      platform: 'Sony PSP Minis',
    });
  });

  it('resolves discussion wording to a concrete local archive title', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: "We're having a discussion about RoboCharm." })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedTitle: 'robocharm',
      resolvedTitle: 'RoboCharm',
      titleMatchStatus: 'exact',
      matchStrategy: 'discussion_subject_exact',
    });
    expect(response.body.game).toMatchObject({
      title: 'RoboCharm',
      platform: 'Arcade MAME',
    });
  });

  it('carries the requested discussion title when no local archive match exists', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: "We're having a discussion about Missing RoboCharm." })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: false,
      game: null,
      source: 'none',
      requestedTitle: 'missing robocharm',
      requestedTitleText: 'Missing RoboCharm',
      catalogStatus: 'miss',
      matchStrategy: 'discussion_subject_miss',
      webFallbackAttempted: false,
    });
  });

  it('blocks titleless pronoun media asks before web fallback or junk game synthesis', async () => {
    global.fetch.mockResolvedValueOnce(webResponse());

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'Can you show me gameplay of that?' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: false,
      game: null,
      images: [],
      source: 'none',
      titlelessPronounQuery: true,
      webFallbackAttempted: false,
      webFallbackStatus: 'not_attempted',
    });
    expect(response.body.primaryImage).toBeNull();
    expect(response.body.primaryMedia).toBeNull();
  });

  it('uses active title and visual intent without letting active platform text select a sequel', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: 'yes',
        active_title: "Dragon's Lair",
        active_platform: 'Daphne',
        active_visual_intent: 'gameplay',
      })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
    });
    expect(response.body.game).toMatchObject({
      title: "Dragon's Lair",
      platform: 'Daphne',
    });
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
    });
    expect(response.body.primaryMedia.url).toContain('Dragon_s%20Lair-01.mp4');
    expect(response.body.primaryMedia.url).not.toContain('Time%20Warp');
  });

  it('turns corrected Dragon Lair answer text into truthful local video alternate media', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({
        message: "Ah, 'Jogging's Lair' sounds like Dragon's Lair. I'll bring up the cabinet for you.",
      })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      resolvedTitle: "Dragon's Lair",
      closestMatchUsed: false,
      requestedMediaFound: false,
      requestedMediaType: 'Arcade - Cabinet',
      localAlternateUsed: true,
      webFallbackAttempted: false,
    });
    expect(response.body.game).toMatchObject({
      title: "Dragon's Lair",
      platform: 'Daphne',
    });
    expect(response.body.game.title).not.toBe('Dragon Slayer');
    expect(response.body.game.title).not.toContain('Time Warp');
    expect(response.body.localAlternateNote).toContain('local Cabinet');
    expect(response.body.primaryMedia).toMatchObject({
      kind: 'video',
      folder: 'LaunchBox Video Snap',
      platform: 'Daphne',
    });
    expect(response.body.primaryMedia.url).toContain('Dragon_s%20Lair-01.mp4');
    expect(response.body.primaryMedia.url).not.toContain('Time%20Warp');
  });

  it('returns local alternates and does not call web when only the requested type is missing', async () => {
    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the cabinet for Local Alternate Game' })
      .expect(200);

    expect(global.fetch).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      found: true,
      source: 'launchbox-xml',
      requestedMediaFound: false,
      requestedMediaType: 'Arcade - Cabinet',
      localAlternateUsed: true,
      webFallbackAttempted: false,
      webFallbackStatus: 'not_attempted',
    });
    expect(response.body.localAlternateNote).toContain('local Cabinet');
    expect(response.body.images[0]).toMatchObject({
      source: 'local',
      folder: 'Box - Front',
    });
  });

  it('uses labeled web fallback only when the matched game has no local media', async () => {
    global.fetch.mockResolvedValueOnce(webResponse());

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the cabinet for No Local Media Game' })
      .expect(200);

    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(response.body).toMatchObject({
      found: true,
      source: 'web',
      requestedMediaFound: false,
      webFallbackAttempted: true,
      webFallbackStatus: 'ok',
    });
    expect(response.body.images[0]).toMatchObject({
      source: 'web',
      sourceProvider: 'wikimedia',
      sourceLabel: 'from the web',
    });
  });

  it('reports web unavailable distinctly from a miss', async () => {
    const warnSpy = jest.spyOn(console, 'warn').mockImplementation(() => {});
    global.fetch.mockResolvedValueOnce({
      ok: false,
      status: 503,
      statusText: 'Service Unavailable',
      json: async () => ({}),
    });

    const response = await request(app)
      .post('/api/dewey/resolve')
      .send({ message: 'show me the cabinet for Web Fail Game' })
      .expect(200);

    expect(response.body).toMatchObject({
      found: true,
      source: 'launchbox-xml',
      webFallbackAttempted: true,
      webFallbackStatus: 'unavailable',
      webFallbackUnavailable: true,
      webFallbackError: { type: 'http', status: 503 },
    });
    expect(response.body.images).toEqual([]);
    expect(warnSpy).toHaveBeenCalledWith(
      '[Dewey Web Image] Fallback unavailable:',
      expect.objectContaining({
        reason: 'http',
        title: 'Web Fail Game',
        status: 503,
      }),
    );
    warnSpy.mockRestore();
  });
});
