package studio.lumen.visuals.mixin;

import studio.lumen.visuals.Effects;

import net.minecraft.client.MinecraftClient;
import net.minecraft.client.network.ClientPlayNetworkHandler;
import net.minecraft.network.packet.s2c.play.EntityDamageS2CPacket;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(ClientPlayNetworkHandler.class)
abstract class DamageMixin {
    @Inject(method="onEntityDamage", at=@At("TAIL"))
    private void lumenHit(EntityDamageS2CPacket packet, CallbackInfo info) {
        MinecraftClient client = MinecraftClient.getInstance();
        if (client.world != null && client.player != null) {
            Effects.damage(client.world, packet.entityId(), packet.createDamageSource(client.world).getAttacker() == client.player);
        }
    }
}

