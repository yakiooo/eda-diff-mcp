// Create a fresh EPRJ3 project in the logged-in editor session.
// Usage: lceda-pro invoke --session $S --ext-uuid eda --code "$(cat scripts/create_project.js)"
const NAME = __CLI__.args.projectName || 'DiffProbe';
const SLUG = __CLI__.args.projectSlug || 'diff-probe';
const DESC = __CLI__.args.description || 'Generated for eda-diff-mcp verification';

const uuid = await eda.dmt_Project.createProject(
  NAME,
  SLUG,
  undefined,
  undefined,
  DESC,
  undefined,
  EDMT_ProjectFileFormat.EPRJ3
);
await eda.dmt_Project.openProject(uuid);
await new Promise((r) => setTimeout(r, 3000));
const info = await eda.dmt_Project.getCurrentProjectInfo();
return { uuid: info.uuid, name: NAME, slug: SLUG, data: info.data };
