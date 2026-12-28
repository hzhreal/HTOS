# HTOS
A Discord bot and app to manage external PS4 or both PS4 and PS5 saves using a jailbroken PS4 or PS5, respectively.

## Features
* Resign encrypted saves.
* Decrypt encrypted saves.
* Encrypt decrypted files into encrypted saves.
* Re-region encrypted saves.
* Change the picture of encrypted saves.
* Change the titles of encrypted saves.
* Quickly resign pre stored saves.
* Convert gamesaves from PS4/PS5 to PC or vice versa (some games require extra implementation, see table below).
* Add quick cheats to your games (available games are in table below).
* Apply Save Wizard quick codes to your saves.
* Create saves from scratch.
* Edit `param.sfo` files
* Library of games supported that need extra implementation (see table below).

## Table of games with extra implementation
Certain games need to have an extra implementation for it to work out of the box.  

| Game                                                     | Second layer        | Console -> PC conversion and vice versa | Quick cheats        | Extra re-region support |
| -------------------------------------------------------- | ------------------- | --------------------------------------- | ------------------- | ----------------------- |
| Alien: Isolation (PS4)                                   | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Balatro (PS4)                                            | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Borderlands 3 (PS4)                                      | :white_check_mark:  | :white_check_mark:                      | :black_circle:      | :white_circle:          |
| Call of Duty: Black Ops (PS4)                            | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Call of Duty: Black Ops II (PS4)                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Castle Crashers Remastered (PS4)                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Crisis Core: Final Fantasy VII (PS4)                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dark Souls: Remastered (PS4)                             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| DC Universe Online (PS4)                                 | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dead Island 1 (PS4)                                      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dead Island 2 (PS4)                                      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dead or Alive 5: Last Round (PS4)                        | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dead or Alive 6 (PS4)                                    | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dead Rising (PS4)                                        | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Death Stranding (PS4)                                    | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Diablo III (PS4)                                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Digimon World: Next Order (PS4)                          | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dying Light 1 (PS4)                                      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dying Light 2 (PS4)                                      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Dying Light: The Beast (PS5)                             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Far Cry 5 (PS4)                                          | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| FINAL FANTASY I-VI Pixel Remaster (PS4)                  | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Ghost of Tsushima (PS4)                                  | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Goat Simulator 3 (PS4)                                   | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Grand Theft Auto V (PS4)                                 | :white_check_mark:  | :white_check_mark:                      | :large_blue_circle: | :white_circle:          |
| Grand Theft Auto VI (PS5)                                | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| GreedFall (PS4)                                          | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Injustice: Gods Among Us: Ultimate Edition (PS4)         | :white_circle:      | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| JoJo's Bizarre Adventure: All-Star Battle R (PS4)        | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Jump Force (PS4)                                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Kingdom Come: Deliverance (PS4)                          | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Kingdom Hearts III (PS4)                                 | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| L.A. Noire (PS4)                                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| LEGO Marvel Super Heroes (PS4)                           | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Like a Dragon: Ishin (PS4)                               | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| LUNAR Remastered Collection (PS4)                        | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Mafia III (PS4)                                          | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Metal Gear Solid V: Ground Zeroes (PS4)                  | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| Metal Gear Solid V: The Definitive Experience (PS4)      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| Metal Gear Solid V: The Phantom Pain (PS4)               | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| Middle-Earth: Shadow of Mordor (PS4)                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Middle-Earth: Shadow of War (PS4)                        | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Minecraft: Legacy Edition (PS4)                          | :white_circle:      | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| Monster Hunter Rise (PS4)                                | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Monster Hunter World: Iceborne (PS4)                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Nioh 2 (PS4)                                             | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| No Man's Sky (PS4)                                       | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| Payday 2: Crimewave Edition (PS4)                        | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| Prince of Persia: The Lost Crown (PS4)                   | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| Raspberry Cube (PS4)                                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Red Dead Redemption 2 (PS4)                              | :white_check_mark:  | :white_check_mark:                      | :large_blue_circle: | :white_circle:          |
| Resident Evil 2 Remake (PS4)                             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil 3 Remake (PS4)                             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil 4 Remake (PS4)                             | :white_check_mark:  | :black_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil 5 (PS4)                                    | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil 6 (PS4)                                    | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil 7: Biohazard (PS4)                         | :white_check_mark:  | :black_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil: Resistance (PS4)                          | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Resident Evil: Revelations 2 (PS4)                       | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_check_mark:      |
| Resident Evil Village (PS4)                              | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Samurai Warriors 4 (PS4)                                 | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Samurai Warriors 4 Empires (PS4)                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Samurai Warriors 4-II (PS4)                              | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| Samurai Warriors: Spirit of Sanada (PS4)                 | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Shantae and the Pirate's Curse (PS4)                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Shin Megami Tensei 5 (PS4)                               | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| STAR OCEAN - THE LAST HOPE - 4K & Full HD Remaster (PS4) | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Stardew Valley (PS4)                                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Strider (PS4)                                            | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Sword Art Online: Fatal Bullet (PS4)                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Tales of Berseria (PS4)                                  | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Tales of Symphonia Remastered (PS4)                      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Terraria (PS4)                                           | :large_blue_circle: | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Evil Within (PS4)                                    | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Last of Us (PS4)                                     | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Last of Us Part II (PS4)                             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Legend of Heroes: Trails beyond the Horizon (PS4)    | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Legend of Heroes: Trails from Zero (PS4)             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Legend of Heroes: Trails of Cold Steel IV (PS4)      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Legend of Heroes: Trails through Daybreak (PS4)      | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Legend of Heroes: Trails through Daybreak II (PS4)   | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| The Legend of Heroes: Trails to Azure (PS4)              | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Tiny Tina's Wonderlands (PS4)                            | :white_check_mark:  | :white_check_mark:                      | :black_circle:      | :white_circle:          |
| Tomb Raider VI: Angel of Darkness (PS4)                  | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Uncharted 2: Remastered (PS4)                            | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Uncharted 3: Remastered (PS4)                            | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Uncharted 4 (PS4)                                        | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Uncharted: The Lost Legacy (PS4)                         | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Uncharted: The Nathan Drake Collection (PS4)             | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| WWE 2K25 (PS4)                                           | :white_check_mark:  | :white_circle:                          | :black_circle:      | :white_circle:          |
| Xenoverse 2 (PS4)                                        | :white_check_mark:  | :large_blue_circle:                     | :black_circle:      | :white_check_mark:      |

> [!NOTE]
> Resigning and re-regioning will mostly work with all games.
> Changing stuff like the save picture or save titles will always work because we are not modifying the savegame, only the metadata.
> So for every other game you can try and test if it will work out of the box.

If you wanna contributions to this list, you can create an issue with information, create a pull request, or contact me on Discord.  

### Explanation of unintuitive table headers
**Second layer**: The savegame can for example have some sort of encryption, compression, or checksum.  
When encrypting, decrypting, or adding quick codes to the save, you will need some sort of way to deal with this. For example using some other program.  
That is, if you want to make modifications to the savegame without corrupting it.  

### Explanation of unintuitive table cells
:white_check_mark:: Assumed to be fully implemented.  

:large_blue_circle:: Partially implemented:  
**Far Cry 5 (PS4)**: Any compressed image data will not be decompressed.  
**Grand Theft Auto V (PS4)**: Only money quick cheat is implemented.  
**Nioh 2 (PS4)**: Checksum fix is for version 01.27 only.  
**No Man's Sky (PS4)**: Only `savedata.hg` is implemented.  
**Payday 2: Crimewave Edition (PS4)**: Only latest save version is supported.  
**Prince of Persia: The Lost Crown (PS4)**: Only `PopSaveGameSlot*.AlkSave` is implemented.  
**Red Dead Redemption 2 (PS4)**: Only money quick cheat is implemented.  
**Samurai Warriors 4-II (PS4)**: Only latest save version is supported.  
**Terraria (PS4)**: Only `.plr` and some `.wld` are implemented.  
**Xenoverse 2 (PS4)**: The conversion will only make the savegame work on the PC save editor.  

:white_circle:: Assumed to not need an implementation, may or may not work.  

:black_circle:: Not implemented.  

## Setup
[SETUP.md](docs/SETUP.md)

## Usage
[USAGE.md](docs/USAGE.md)

## No jailbroken console?
* Join my [Discord](https://discord.gg/fHfmjaCXtb) where the bot is hosted, free to use and often hosted.

## Acknowledgements
* [Alfizari](https://github.com/alfizari)
* [Alfizari](https://github.com/alfizari): [Castle-Crashers-Remastered-Save-Decrypt-PS4](https://github.com/alfizari/Castle-Crashers-Remastered-Save-Decrypt-PS4)
* [Alfizari](https://github.com/alfizari): [Dark-Souls-Remastered-Save-decrypt-PS4](https://github.com/alfizari/Dark-Souls-Remastered-Save-decrypt-PS4)
* [Alfizari](https://github.com/alfizari): [GTA-6-Save-decrypt](https://github.com/alfizari/GTA-6-Save-decrypt)
* [Alfizari](https://github.com/alfizari): [Monster-Hunter-World-Save-Decrypt-PS4](https://github.com/alfizari/Monster-Hunter-World-Save-Decrypt-PS4)
* [AxrzZ](https://github.com/AxrzZ)
* [Batang](https://github.com/B-a-t-a-n-g)
* [Batang](https://github.com/B-a-t-a-n-g): [Dying_Light_2_Checksum](https://github.com/B-a-t-a-n-g/Dying_Light_2_Checksum)
* [Bawsdeep](https://gitlab.com/BawsDeep): [di2-checksums](https://gitlab.com/BawsDeep/di2-checksums)
* [Bawsdeep](https://gitlab.com/BawsDeep): [xenoverse2-crypt-checksum](https://gitlab.com/BawsDeep/xenoverse2-crypt-checksum)
* [Bawsdeep](https://gitlab.com/BawsDeep): [xenoverse2-converter](https://gitlab.com/BawsDeep/xenoverse2-converter)
* [Brotherguns](https://github.com/brotherguns)
* [Bucanero](https://github.com/bucanero): [apollo-lib](https://github.com/bucanero/apollo-lib)
* [Bucanero](https://github.com/bucanero): [pfd_sfo_tools](https://github.com/bucanero/pfd_sfo_tools)
* [Bucanero](https://github.com/bucanero): [save-decrypters](https://github.com/bucanero/save-decrypters)
* [DylanBBK](https://github.com/dylanbbk)
* [iCraze](https://github.com/iCrazeiOS)
* [Monkeyman192](https://github.com/monkeyman192): [MBINCompiler](https://github.com/monkeyman192/MBINCompiler)
* [Team-Alua](https://github.com/Team-Alua): [Cecie](https://github.com/Team-Alua/cecie.nim)
* [That-Kidd](https://github.com/That-Kidd)
* [Zhaxxy](https://github.com/Zhaxxy): [rdr2_enc_dec](https://github.com/Zhaxxy/rdr2_enc_dec)
* [Zhaxxy](https://github.com/Zhaxxy): [xenoverse2_ps4_decrypt](https://github.com/Zhaxxy/xenoverse2_ps4_decrypt)

