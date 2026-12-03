package studio.lumen.visuals;

import com.google.gson.Gson;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.util.InputUtil;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.entity.LivingEntity;
import net.minecraft.particle.ParticleTypes;
import net.minecraft.util.math.Vec3d;
import org.lwjgl.glfw.GLFW;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.HashMap;
import java.util.Map;

public final class Effects {
    static final String[] NAMES = {"Естественная", "Шалфей", "Закат", "Аметист"};
    private static final Vec3d[] COLORS = {Vec3d.ZERO, new Vec3d(.45,.81,.65), new Vec3d(.97,.56,.37), new Vec3d(.65,.48,.9)};
    private static final Path FILE = FabricLoader.getInstance().getConfigDir().resolve("lumen-visuals.json");
    static final Settings settings = load();
    private static final Map<Integer,Integer> hits = new HashMap<>();
    private static ClientWorld world;
    private static int clock;
    private static boolean keyDown;

    static class Settings {
        int palette = 1;
        boolean victory = true;
        boolean trail = false;
    }

    private static Settings load() {
        try {
            Settings s = new Gson().fromJson(Files.readString(FILE), Settings.class);
            if (s != null && s.palette >= 0 && s.palette < NAMES.length) return s;
        } catch (Exception ignored) { }
        return new Settings();
    }

    static void save() {
        try {
            Files.createDirectories(FILE.getParent());
            Path tmp = Files.createTempFile(FILE.getParent(), "lumen-", ".json");
            Files.writeString(tmp, new Gson().toJson(settings));
            Files.move(tmp, FILE, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            org.slf4j.LoggerFactory.getLogger("Lumen Visuals").warn("Could not save visual settings", e);
        }
    }

    public static Vec3d sky(Vec3d original) {
        if (settings.palette == 0) return original;
        double brightness = Math.max(original.x, Math.max(original.y, original.z));
        return original.lerp(COLORS[settings.palette].multiply(brightness), .68);
    }

    public static void damage(ClientWorld sourceWorld, int id, boolean byPlayer) {
        sync(sourceWorld);
        if (byPlayer) hits.put(id, clock + 80);
        else hits.remove(id);
    }

    private static void sync(ClientWorld current) {
        if (world != current) {
            world = current;
            hits.clear();
            clock = 0;
        }
    }

    public static void tick(MinecraftClient client) {
        sync(client.world);
        if (world == null || client.player == null) return;
        ++clock;
        boolean pressed = InputUtil.isKeyPressed(client.getWindow().getHandle(), GLFW.GLFW_KEY_RIGHT_SHIFT);
        if (pressed && !keyDown && client.currentScreen == null) client.setScreen(new VisualScreen());
        keyDown = pressed;
        var player = client.player;
        if (settings.trail && clock % 3 == 0 && player.getVelocity().horizontalLengthSquared() > .001) {
            world.addParticle(ParticleTypes.END_ROD, player.getX(), player.getY()+.14, player.getZ(), 0, .012, 0);
        }
        var entries = hits.entrySet().iterator();
        while (entries.hasNext()) {
            var entry = entries.next();
            var entity = world.getEntityById(entry.getKey());
            if (clock > entry.getValue() || !(entity instanceof LivingEntity living)) {
                entries.remove();
            } else if (living.isDead() || living.deathTime > 0) {
                if (settings.victory) {
                    for (int i=0; i<28; i++) {
                        double angle = 2*Math.PI*i/28;
                        double x = Math.cos(angle), z = Math.sin(angle);
                        world.addParticle(ParticleTypes.FIREWORK, living.getX()+x*.35, living.getBodyY(.58),
                            living.getZ()+z*.35, x*.12, .06+(i%4)*.025, z*.12);
                    }
                }
                entries.remove();
            }
        }
    }

    private Effects() { }
}

