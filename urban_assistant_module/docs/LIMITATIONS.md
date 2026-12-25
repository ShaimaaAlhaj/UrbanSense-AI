# Remaining limitations

## Needs an action from the project owner

1. **Revoke the old ArcGIS key.** It was shown in a conversation. It is not used or stored anywhere in the project, but only the account owner can cancel it. Then type the new key into the launcher.
2. **Esri pictures have not been tested against the real service since Phase 13.** They worked with a real key in Phase 12C, before the proxy was changed. The new proxy passed 19 of 19 checks against a stand-in provider: refused key, rate limit, timeout, bad content. Sentinel-2 pictures work without a key.

## Language

3. On the third set of new questions, seen for the first time by the then current version, the assistant answered **40 of 50 cases correctly**. That is the fairest estimate for unseen wording. The scores after correction are higher because those questions were used to correct it.
4. All test questions were written for this project, not collected from residents. An independent blind test with real users is still needed.
5. No dialect classifier is trained or connected. The 291 pilot sentences are synthetic and none is human-approved.
6. A scenario question without a place, such as «لو زدنا التشجير 3 نقاط», runs for the whole city and says so. Two test cases expected a question instead. They stay counted as failures.

## Science

7. All temperatures are summer land surface temperature, 2021–2025 median. They are not air temperature and not current.
8. The scenario model has a mean absolute error of 0.96 °C. Many simulated changes are smaller than that. Read them as a comparison between places, not as a forecast.
9. Some cells warm in the scenarios. The site shows their share and does not hide them.
10. The heat priority index is experimental and has had no independent validation. High and Critical make up 30 % of the city by definition.
11. Tree eligibility targets the hottest 20 % of cells. In Sweileh no cell qualifies: 1,911 of 1,914 are below the threshold and the other 3 have no built-up area. This is a targeting rule, not a verdict on planting.
12. Two population datasets exist: WorldPop 2020 on the heat page, WorldPop 2025 in the index. Two land cover sources exist: ESA WorldCover for tree shares, Dynamic World for the land cover map. They can disagree in a cell.
13. The reflective pavement scenario is exploratory. Its layer has not been validated in the field.

## Geography

14. The grid covers 415 km². Large parts of some districts lie outside it, for example 97 % of Sahab. The answers state the coverage.
15. Most neighbourhoods have no documented boundary, so the area must be drawn.

## Traffic

16. Traffic covers one corridor, Queen Rania Street, with one saved simulation run per scenario. Single runs show no spread, so small differences mean little.
17. The source files disagree. The saved baseline gives 34.46 km/h, while `comprehensive_scenarios_report.json` in the original traffic project says 12.8 km/h. The site shows the saved run. The traffic team should settle which is right.
18. A constant in the original `control_brt_priority.py` (line 113) sets the "+34.5 %" passenger gain. It is not a simulation result, so the site no longer shows it.

## Operation

19. Conversations are kept in memory for 45 minutes and are lost when the server stops.
20. The test computer had 0.2 to 0.4 GB of free memory during the tests. The server needs about 0.6 to 0.7 GB. Closing other programs makes the first scenario faster.
21. The "Sign in" button leads to a page that needs a separate service on port 8000. The rest of the site does not need it.
22. The site is for local use. It has no hosting, HTTPS or account checks for a public launch.
