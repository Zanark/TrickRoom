using System.Collections.Generic;
using UnityEngine;

namespace TrickRoom.Bridge
{
    // Event-based controls also work without installing Unity's Input System package.
    public sealed class IndependentFlyCamera : MonoBehaviour
    {
        public float speed = 2, sensitivity = .2f;
        readonly HashSet<KeyCode> held = new HashSet<KeyCode>();
        bool looking;
        float yaw, pitch;

        void OnEnable()
        {
            yaw = transform.eulerAngles.y;
            pitch = Mathf.DeltaAngle(0, transform.eulerAngles.x);
        }
        void OnGUI()
        {
            var e = Event.current;
            if (e.type == EventType.KeyDown) held.Add(e.keyCode);
            if (e.type == EventType.KeyUp) held.Remove(e.keyCode);
            if (e.type == EventType.MouseDown && e.button == 1) looking = true;
            if (e.type == EventType.MouseUp && e.button == 1) looking = false;
            if (e.type == EventType.MouseDrag && looking && e.button == 1)
            { Step(Vector3.zero, e.delta, 0); e.Use(); }
            if (e.type == EventType.KeyDown && e.keyCode == KeyCode.Escape)
            { looking = false; held.Clear(); }
        }
        float Axis(KeyCode positive, KeyCode negative)
            => (held.Contains(positive) ? 1 : 0) - (held.Contains(negative) ? 1 : 0);
        void Update()
        {
            var wish = new Vector3(Axis(KeyCode.D, KeyCode.A), Axis(KeyCode.E, KeyCode.Q), Axis(KeyCode.W, KeyCode.S));
            Step(wish, Vector2.zero, Time.unscaledDeltaTime,
                held.Contains(KeyCode.LeftShift) || held.Contains(KeyCode.RightShift));
        }
        public void Step(Vector3 wish, Vector2 mouse, float dt, bool precision = false)
        {
            yaw += mouse.x * sensitivity;
            pitch = Mathf.Clamp(pitch + mouse.y * sensitivity, -89, 89);
            transform.rotation = Quaternion.Euler(pitch, yaw, 0);
            wish = Vector3.ClampMagnitude(wish, 1);
            var direction = Vector3.ClampMagnitude(
                transform.right * wish.x + Vector3.up * wish.y + transform.forward * wish.z, 1);
            transform.position += direction * (speed * (precision ? .5f : 1) * Mathf.Clamp(dt, 0, .1f));
        }
        void OnApplicationFocus(bool focused) { if (!focused) { held.Clear(); looking = false; } }
        void OnDisable() { held.Clear(); looking = false; }
    }
}
