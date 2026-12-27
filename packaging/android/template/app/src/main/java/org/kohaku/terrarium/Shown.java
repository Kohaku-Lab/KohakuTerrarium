/*
 * KohakuTerrarium Android — which files of KohakuTerrarium other apps can be given, and where each lies.
 *
 * The folders creatures write in, and nothing beside them: keys, logins,
 * sessions and programs lie in the same private folder of the app.  A file
 * is named by its area and the way in it, ``work:tea-shop/menu.md``.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class Shown {
    /** The folder it begins with; the other areas stand in it too. */
    static final String TOP = "work:";
    static final String GEMS = "gems:";
    /** What the file view of KohakuTerrarium leaves out: ``_SKIP_NAMES`` of ``workspace/files.py``. */
    static final Set<String> LEFT_OUT = new HashSet<>(Arrays.asList(
        "__pycache__", ".git", "node_modules", ".venv", "venv", ".mypy_cache", ".ruff_cache",
        ".pytest_cache", ".tox", ".eggs"
    ));
    private static final String LEFT_OUT_END = ".egg-info";
    private static final List<String> OF_A_GEM = Arrays.asList("home", "changes");

    private final File phone;
    // Area -> its folder; the one of the Gems is a folder for each.
    private final Map<String, File> areas = new LinkedHashMap<>();

    /** ``phone`` is the folder of the KohakuTerrarium of this phone, ``member`` of the one that works for a computer. */
    Shown(File phone, File member) {
        this.phone = phone;
        areas.put("work", new File(phone, "work"));
        areas.put("project", new File(phone, "project"));
        areas.put("buds", new File(phone, "buds"));
        areas.put("member", new File(member, "buds"));
    }

    // ── what is there ────────────────────────────────────────────────

    /** The file of ``id``; null for the list of the Gems, which is none. */
    File file(String id) throws FileNotFoundException {
        if (GEMS.equals(id)) return null;
        File base = baseOf(id);
        String way = wayOf(id);
        for (String part : way.isEmpty() ? new String[0] : way.split("/", -1)) {
            boolean leads = part.isEmpty() || part.equals(".") || part.equals("..");
            if (leads || part.indexOf('\0') >= 0 || isLeftOut(part)) {
                throw new FileNotFoundException(id);
            }
        }
        File file = way.isEmpty() ? base : new File(base, way);
        if (!isShown(file, realBases())) throw new FileNotFoundException(id);
        return file;
    }

    /** The names of what a folder holds, as the file view of KohakuTerrarium shows it. */
    List<String> inside(String id) throws FileNotFoundException {
        List<String> found = new ArrayList<>();
        if (GEMS.equals(id)) {
            for (String base : gems()) if (holds(base)) found.add(base);
            return found;
        }
        if (TOP.equals(id)) {
            for (String area : areas.keySet()) {
                if (!TOP.equals(area + ":") && holds(area + ":")) found.add(area + ":");
            }
            if (!inside(GEMS).isEmpty()) found.add(GEMS);
        }
        File folder = file(id);
        String[] names = folder.list();
        if (names == null) throw new FileNotFoundException(id);
        Arrays.sort(names);
        List<File> shown = realBases();
        for (String name : names) {
            File one = new File(folder, name);
            // A link may lead out of the folders, or nowhere.
            if (!isLeftOut(name) && one.exists() && isShown(one, shown)) found.add(below(id, name));
        }
        return found;
    }

    /** Whether ``id`` is a folder of its own that is neither renamed nor deleted. */
    boolean isBase(String id) {
        return wayOf(id).isEmpty();
    }

    /** Whether ``id`` lies below ``above``, wherever a link on the way leads. */
    boolean isBelow(String above, String id) {
        try {
            File file = file(id);
            if (TOP.equals(above)) return true;
            if (GEMS.equals(above)) return id.startsWith(GEMS);
            return file != null && isIn(real(file), real(file(above)));
        } catch (IOException e) {
            return false;
        }
    }

    /** What names the file at ``path``; null when it is in none of the folders. */
    String idOf(File path) {
        try {
            File wanted = real(path);
            for (Map.Entry<String, File> one : bases().entrySet()) {
                File base = real(one.getValue());
                if (wanted.equals(base)) return one.getKey();
                if (isIn(wanted, base)) {
                    String way = base.toPath().relativize(wanted.toPath()).toString();
                    String id = below(one.getKey(), way.replace(File.separatorChar, '/'));
                    file(id);
                    return id;
                }
            }
        } catch (IOException e) {
            return null;
        }
        return null;
    }

    /** The folder ``id`` lies in. */
    String above(String id) {
        if (isBase(id)) return id.startsWith(GEMS) && !GEMS.equals(id) ? GEMS : TOP;
        int cut = id.lastIndexOf('/');
        String above = cut < 0 ? "" : id.substring(0, cut);
        String base = baseIdOf(id);
        return above.length() < base.length() ? base : above;
    }

    /** ``id`` of a Gem's folder -> the folder of that Gem. */
    File gemOf(String id) {
        return new File(new File(phone, "gems"), id.substring(GEMS.length()).split("/")[0]);
    }

    // ── what is changed ──────────────────────────────────────────────

    /** Make a file or a folder in ``at``; a name that is taken gets a number. */
    String make(String at, String name, boolean folder) throws IOException {
        File into = file(at);
        if (into == null) throw new FileNotFoundException(at);
        String free = free(into, clean(name));
        Path made = file(below(at, free)).toPath();
        if (folder) Files.createDirectory(made);
        else Files.createFile(made);
        return below(at, free);
    }

    /** Give ``id`` another name; one that is taken is refused. */
    String rename(String id, String name) throws IOException {
        File file = entry(id);
        String now = clean(name);
        if (now.equals(file.getName())) return id;
        String renamed = below(above(id), now);
        Files.move(file.toPath(), file(renamed).toPath());
        return renamed;
    }

    /** Delete a file or a folder with what it holds; of a link the link alone. */
    void delete(String id) throws IOException {
        Files.walkFileTree(entry(id).toPath(), new SimpleFileVisitor<Path>() {
            @Override
            public FileVisitResult visitFile(Path one, BasicFileAttributes about) throws IOException {
                Files.delete(one);
                return FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult postVisitDirectory(Path one, IOException wrong) throws IOException {
                if (wrong != null) throw wrong;
                Files.delete(one);
                return FileVisitResult.CONTINUE;
            }
        });
    }

    private File entry(String id) throws FileNotFoundException {
        File file = file(id);
        boolean there = file != null && Files.exists(file.toPath(), LinkOption.NOFOLLOW_LINKS);
        if (!there || isBase(id)) throw new FileNotFoundException(id);
        return file;
    }

    private static String clean(String name) {
        String one = name == null ? "" : name.replace('/', '_').replace('\0', '_').trim();
        return one.isEmpty() || one.equals(".") || one.equals("..") ? "_" : one;
    }

    private static String free(File folder, String name) {
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name;
        String ending = dot > 0 ? name.substring(dot) : "";
        String free = name;
        for (int at = 1; Files.exists(new File(folder, free).toPath(), LinkOption.NOFOLLOW_LINKS); at++) {
            free = stem + " (" + at + ")" + ending;
        }
        return free;
    }

    // ── where it lies ────────────────────────────────────────────────

    private static String below(String id, String name) {
        // A folder may be called ``a:`` itself.
        return id.indexOf(':') == id.length() - 1 ? id + name : id + "/" + name;
    }

    /** ``work:`` of ``work:a/b``, ``gems:nori/home`` of ``gems:nori/home/a/b``. */
    private static String baseIdOf(String id) {
        int colon = id.indexOf(':');
        if (!id.startsWith(GEMS)) return id.substring(0, colon + 1);
        String[] parts = id.substring(GEMS.length()).split("/", 3);
        return parts.length < 2 ? GEMS : GEMS + parts[0] + "/" + parts[1];
    }

    private static String wayOf(String id) {
        String way = id.substring(baseIdOf(id).length());
        return id.startsWith(GEMS) && way.startsWith("/") ? way.substring(1) : way;
    }

    private File baseOf(String id) throws FileNotFoundException {
        File base = bases().get(baseIdOf(id));
        if (base == null) throw new FileNotFoundException(id);
        return base;
    }

    private Map<String, File> bases() {
        Map<String, File> found = new LinkedHashMap<>();
        for (Map.Entry<String, File> one : areas.entrySet()) {
            if (isItself(one.getValue())) found.put(one.getKey() + ":", one.getValue());
        }
        for (String id : gems()) {
            File base = new File(phone, "gems/" + id.substring(GEMS.length()));
            if (isItself(base)) found.put(id, base);
        }
        return found;
    }

    private List<String> gems() {
        List<String> found = new ArrayList<>();
        String[] all = new File(phone, "gems").list();
        if (all == null) return found;
        Arrays.sort(all);
        for (String gem : all) for (String part : OF_A_GEM) found.add(GEMS + gem + "/" + part);
        return found;
    }

    private boolean holds(String base) {
        try {
            return !inside(base).isEmpty();
        } catch (FileNotFoundException e) {
            return false;
        }
    }

    /** Whether a base is a folder in its place, and no link that a creature put there. */
    private boolean isItself(File base) {
        try {
            File home = base.toPath().startsWith(phone.toPath()) ? phone : base.getParentFile();
            Path way = home.toPath().relativize(base.toPath());
            return base.isDirectory() && real(base).equals(new File(real(home), way.toString()));
        } catch (IOException e) {
            return false;
        }
    }

    private List<File> realBases() {
        List<File> found = new ArrayList<>();
        try {
            for (File base : bases().values()) found.add(real(base));
        } catch (IOException e) {
            return new ArrayList<>();
        }
        return found;
    }

    /** Whether the file itself, wherever links lead to it, is in one of the folders and not left out there. */
    private static boolean isShown(File file, List<File> realFolders) {
        try {
            File real = real(file);
            for (File folder : realFolders) {
                if (!isIn(real, folder)) continue;
                for (Path part : folder.toPath().relativize(real.toPath())) {
                    if (isLeftOut(part.toString())) return false;
                }
                return true;
            }
            return false;
        } catch (IOException e) {
            return false;
        }
    }

    private static boolean isLeftOut(String name) {
        return LEFT_OUT.contains(name) || name.endsWith(LEFT_OUT_END);
    }

    private static boolean isIn(File file, File folder) {
        return file.toPath().startsWith(folder.toPath());
    }

    /**
     * Where ``file`` lies once every link is followed; it need not be there yet.
     *
     * A link to what is not there is refused: writing to it would make the file it names.
     */
    private static File real(File file) throws IOException {
        Path path = file.toPath().toAbsolutePath();
        if (Files.exists(path)) return path.toRealPath().toFile();
        File above = path.toFile().getParentFile();
        if (above == null || Files.isSymbolicLink(path)) throw new FileNotFoundException(file.getPath());
        return new File(real(above), file.getName());
    }
}
