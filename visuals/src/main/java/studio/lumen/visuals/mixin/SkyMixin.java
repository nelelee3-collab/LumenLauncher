package studio.lumen.visuals.mixin;

import studio.lumen.visuals.Effects;

import net.minecraft.client.world.ClientWorld;
import net.minecraft.util.math.Vec3d;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(ClientWorld.class)
abstract class SkyMixin {
    @Inject(method="getSkyColor", at=@At("RETURN"), cancellable=true)
    private void lumenSky(Vec3d pos, float delta, CallbackInfoReturnable<Vec3d> result) {
        result.setReturnValue(Effects.sky(result.getReturnValue()));
    }
}

