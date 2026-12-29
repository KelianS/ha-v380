# <img src="docs/icon.svg" alt="" width="40"> V380 Local

**Turn the head of a V380 camera from Home Assistant, in the camera's own protocol (reverse
engineered), on your own network: no cloud, no V380 account.**

Integrations like "V380 Cloud" go through the maker's servers; this one speaks directly to the camera.
This project is not affiliated with Home Assistant or the maker of V380.

> [!NOTE]
> Early version, tried on one real camera. See [what is proven](#what-is-proven).

## The problem

A V380 Pro camera gives its picture to Home Assistant over ONVIF, but not its head: asked that way,
it turns for 1 to 3 seconds and cannot be stopped. On its own port, the one the V380 application
uses, it can turn by short steps.

## What it does

You type the address of the camera and its account. You get four buttons, named as Home Assistant
names those of Tapo cameras: **Pan left**, **Pan right**, **Tilt up** and **Tilt down**. A press turns
the head for 0.3 second, then stops it. **Step duration** changes that time.

Nothing else: the picture stays with ONVIF. Once added, the camera is only spoken to when you press.

<!-- ha-marketplace:exclude-start -->
## Install

Search **V380 Local** in **Settings > Marketplace**, then install it: its setup opens by itself. Until
it is listed there,
[open this repository in it](https://my.home-assistant.io/redirect/hacs_repository/?owner=KelianS&repository=ha-v380-local&category=integration).

Or by hand, from the folder of your Home Assistant configuration:

```sh
rm -rf custom_components/v380_local
curl -L https://github.com/KelianS/ha-v380-local/archive/main.tar.gz |
  tar xz --strip-components=1 ha-v380-local-main/custom_components/v380_local
```

Restart Home Assistant, then go to **Settings > Devices & services > Add integration** and pick
**V380 Local**.

To update by hand: the same, and a restart. To remove it: delete your cameras on that same page,
uninstall it in the Marketplace or delete the folder, restart.
<!-- ha-marketplace:exclude-end -->

## What is proven

[`specs/`](specs/) says what works. Every line of it is played on a real Home Assistant, with a
simulated camera that takes a login as a real one was recorded to.

On one real V380 Pro: it gives its number by itself, left is left and up is up, a step stops by itself,
and **Step duration** changes how far it goes.

Still to show: other models.

## Where it comes from

The protocol was read in [prsyahmi/v380](https://github.com/prsyahmi/v380), through
[Vyzio](https://github.com/KelianS/vyzio). To add cameras to Home Assistant without knowing their
protocol, see [Easy Cameras](https://github.com/KelianS/ha-easy-cameras).

## License

[Apache 2.0](LICENSE)
