package studio.lumen.visuals;

import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;

final class VisualScreen extends Screen {
    VisualScreen() { super(Text.literal("Северный свет")); }

    private void row(int y, String label, Runnable action) {
        addDrawableChild(ButtonWidget.builder(Text.literal(label), button -> {
            action.run();
            Effects.save();
            clearAndInit();
        }).dimensions(width/2-105, y, 210, 20).build());
    }

    @Override protected void init() {
        var config = Effects.settings;
        int y = height/2-28;
        row(y, "Небо · "+Effects.NAMES[config.palette], () -> config.palette=(config.palette+1)%Effects.NAMES.length);
        row(y+24, "Искры победы · "+on(config.victory), () -> config.victory=!config.victory);
        row(y+48, "Светящийся след · "+on(config.trail), () -> config.trail=!config.trail);
        addDrawableChild(ButtonWidget.builder(Text.literal("Готово"), button -> close())
            .dimensions(width/2-105,y+79,210,20).build());
    }

    private String on(boolean value) { return value ? "Вкл" : "Выкл"; }

    @Override public void render(DrawContext ctx, int mouseX, int mouseY, float delta) {
        super.render(ctx, mouseX, mouseY, delta);
        ctx.drawCenteredTextWithShadow(textRenderer, "LUMEN  /  СЕВЕРНЫЙ СВЕТ", width/2, height/2-62, 0xffc7e9ae);
        ctx.drawCenteredTextWithShadow(textRenderer, "Клиентские визуалы", width/2, height/2-47, 0xffbccbbd);
    }

    @Override public boolean shouldPause() { return false; }
}

