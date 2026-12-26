# <img src="docs/icon.svg" alt="" width="40"> V380 Local

**Turn the head of a V380 camera from Home Assistant, in the camera's own protocol (reverse
engineered), on your own network: no cloud, no V380 account.**

Integrations like "V380 Cloud" go through the maker's servers; this one speaks directly to the camera.
This project is not affiliated with Home Assistant or the maker of V380.

> [!NOTE]
> Early version, played on a simulated camera only. See
> [what a real camera still has to show](#not-proven-on-a-real-camera).

## The problem

A V380 Pro camera gives its picture to Home Assistant over ONVIF, but not its head: asked that way,
it turns for 1 to 3 seconds and cannot be stopped. On its own port, the one the V380 application
uses, it can turn by short steps.

## What it does

You type the address of the camera and its account. You get four buttons, named as Home Assistant
names those of Tapo cameras: **Pan left**, **Pan right**, **Tilt up** and **Tilt down**. A press turns
the head for 0.3 second, then stops it. **Step duration** changes that time.

Nothing else: the picture stays with ONVIF. The camera is only spoken to when you press.

## Install

From the Marketplace (HACS):
[open this repository in it](https://my.home-assistant.io/redirect/hacs_repository/?owner=KelianS&repository=ha-v380-local&category=integration),
then download.

Or from the folder of your Home Assistant configuration:

```sh
rm -rf custom_components/v380_local
curl -L https://github.com/KelianS/ha-v380-local/archive/main.tar.gz |
  tar xz --strip-components=1 ha-v380-local-main/custom_components/v380_local
```

Restart Home Assistant, then go to **Settings > Devices & services > Add integration** and pick
**V380 Local**.

To update: the same, and a restart. To remove it: delete your cameras on that same page, delete the
folder, restart.

If you installed the earlier `v380`: remove the camera, uninstall it in the Marketplace (or delete
`custom_components/v380` if you used the command), install, then add the camera again.

## Not proven on a real camera

[`specs/`](specs/) says what works. Every line of it is played on a real Home Assistant, with a
simulated camera that takes a login as a real one was recorded to.

A real camera still has to show:

- how long and how far a step turns its head. What ends a move was never measured: the head is
  sent its direction again and again for the time of the step, then a stop;
- that left is left, and up is up;
- that it gives its number without an account, which saves you from typing it;
- how it opens its video, which nobody recorded.

## Where it comes from

The protocol was read in [prsyahmi/v380](https://github.com/prsyahmi/v380), through
[Vyzio](https://github.com/KelianS/vyzio). To add cameras to Home Assistant without knowing their
protocol, see [Easy Cameras](https://github.com/KelianS/ha-easy-cameras).

## License

[Apache 2.0](LICENSE)
