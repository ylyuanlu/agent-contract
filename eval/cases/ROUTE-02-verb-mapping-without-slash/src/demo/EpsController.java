package demo;

import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 动词映射的路径不带前导斜杠：Spring 照样认，抽取器不能丢。
 */
@RestController
public class EpsController {

    @PostMapping("eps")
    public Object add() {
        return null;
    }
}
