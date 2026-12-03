package studio.lumen.visuals.mixin;

import studio.lumen.visuals.Effects;

import net.minecraft.client.MinecraftClient;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(MinecraftClient.class)
abstract class TickMixin {
    @Inject(method="tick", at=@At("TAIL"))
    private void lumenTick(CallbackInfo info) {
        Effects.tick((MinecraftClient)(Object)this);
    }
}

