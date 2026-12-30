# R4 visual Camera Map

Open **Camera map**, choose a camera under its location and place it on the diagram. Drag to move it or use the arrow keys while it has focus. Drag the background to pan and use the canvas controls to zoom. Create a directed transition or shared view in the connection inspector. Reverse travel is a separate transition. Travel times are optional. An untimed link contributes adjacency without a travel-time prior. Diagram position has no physical scale.

Undo and redo changes before publication. The draft is stored per site in the current browser and survives a reload. Published revisions persist in PostgreSQL with both positions and relationships. Review the changes before publishing. Conflicting edits return HTTP 409 and the draft stays in the browser. Open **Published revisions** to load a historical map as a draft and publish it as a new revision. Setup links to the same editor.

The additive `0016_topology_layout` migration gives previous revisions an empty layout. When an existing map has relationships but no saved layout, the editor places linked cameras on a starter grid. It leaves other cameras in the location list for placement. Existing searches retain their selected topology revision.

## Preview verification

- On the dedicated **R4 Map Verification** site, Chrome placed four cameras, moved a node, exercised undo and redo, and restored the draft after reload.
- Revision 1 contained Gate → Lobby, Lobby → Stairs and an overlapping lobby view. A stale publication was rejected with HTTP 409. The API rejected a position for a camera outside the site with HTTP 422.
- A nearby search for Gate area resolved Gate and Lobby, recorded topology revision 1 and planned zero new video jobs. The test site has no recordings, so this check measured graph-based scope expansion.
- A narrower revision was published, and the existing search plan still pointed to revision 1. The historical map was loaded and published as revision 3. The editor fit a 390-pixel browser viewport.
- The focused topology and prompt suite passed 13 tests. TypeScript and the production Docker build passed.
